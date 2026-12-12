from pathlib import Path
rt=Path(r"D:\Rubika Bot Builder")
def rd(p): return p.read_text(encoding="utf-8-sig")
def wr(p,s): p.write_text(s,encoding="utf-8")
def rep(s,a,b,label):
    if a not in s: raise RuntimeError("ANCHOR MISSING: "+label)
    return s.replace(a,b,1)

# Missing import used by NXB asset validation.
p=rt/"src/engine/nxb_package.py"
s=rd(p)
if "import re\n" not in s:
    s=s.replace("import mimetypes\n","import mimetypes\nimport re\n",1)
wr(p,s)

# Validation for project-file select and file-send nodes.
p=rt/"src/engine/validation.py"
s=rd(p)
marker='''    elif node.kind == "file.receive":
'''
extra='''    elif node.kind == "file.project":
        asset_id = config.get("asset_id")
        variable = config.get("variable")
        if not isinstance(asset_id, str) or not re.fullmatch(r"[a-f0-9]{64}", asset_id):
            raise GraphValidationError(f"Node {node.node_id} has an invalid project asset ID.")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid project file variable.")

    elif node.kind == "file.send":
        variable = config.get("file_variable")
        if not isinstance(variable, str) or not variable.isidentifier() or len(variable) > 64:
            raise GraphValidationError(f"Node {node.node_id} has an invalid file variable.")

'''
s=rep(s,marker,extra+marker,"validate file project/send")
wr(p,s)

# Runtime: file sender, project asset lookup, file send, and graceful failure output.
p=rt/"src/engine/runtime.py"
s=rd(p)
s=rep(s,'''        file_store=None,
        file_downloader=None,
    ) -> None:''','''        file_store=None,
        file_downloader=None,
        file_sender=None,
    ) -> None:''',"file_sender param")
s=rep(s,'''        self.file_store = file_store
        self.file_downloader = file_downloader
''','''        self.file_store = file_store
        self.file_downloader = file_downloader
        self.file_sender = file_sender
''',"file_sender property")
marker='''        if node.kind in {"file.inspect", "file.exists", "file.delete"}:
'''
extra='''        if node.kind == "file.project":
            if self.file_store is None:
                raise RuntimeError("Project file storage is not configured.")
            asset_id = str(config["asset_id"])
            items = await asyncio.to_thread(
                self.file_store.list_files, context.bot_id, "bot", None, limit=100,
            )
            metadata = next((item for item in items if item.get("sha256") == asset_id), None)
            if metadata is None:
                return "not_found"
            context.variables[str(config["variable"])] = "file://" + metadata["file_id"]
            return "success"

        if node.kind == "file.send":
            if self.file_store is None or self.file_sender is None:
                raise RuntimeError("File sending is not configured.")
            reference = str(context.variables.get(str(config["file_variable"]), ""))
            file_id = reference[7:] if reference.startswith("file://") else ""
            metadata = await asyncio.to_thread(
                self.file_store.get_metadata, context.bot_id, file_id,
                user_id=context.sender_id, chat_id=context.chat_id,
            )
            if metadata is None:
                return "failed"
            data = await asyncio.to_thread(self.file_store.read_bytes, metadata)
            try:
                await self.file_sender(
                    context.bot_id, context.chat_id, metadata["filename"],
                    metadata["mime_type"], data,
                )
            except Exception as exc:
                logger.warning("File send failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            return "sent"

'''
s=rep(s,marker,extra+marker,"runtime project/send")
old='''            data = await self.file_downloader(
                context.bot_id, context.incoming_file_id, int(config["max_bytes"])
            )
            scope = str(config["scope"])
'''
new='''            try:
                data = await self.file_downloader(
                    context.bot_id, context.incoming_file_id, int(config["max_bytes"])
                )
            except Exception as exc:
                logger.warning("Incoming file download failed for bot %s (%s)", context.bot_id, type(exc).__name__)
                return "failed"
            scope = str(config["scope"])
'''
s=rep(s,old,new,"file receive failed output")
wr(p,s)

# Rubika file upload -> sendFile adapter. Upload URL is accepted only from Rubika's API and HTTPS.
p=rt/"src/rubika/client.py"
s=rd(p)
if "import uuid\n" not in s:
    s=s.replace("import time\n","import time\nimport uuid\n",1)
marker='''        return await asyncio.to_thread(download)
'''
method='''        return await asyncio.to_thread(download)

    async def send_file(
        self, chat_id: str, filename: str, mime_type: str, data: bytes,
        *, max_bytes: int = 3 * 1024 * 1024,
    ) -> str:
        """Upload a bounded file through Rubika's upload URL, then send it by file_id."""
        if not isinstance(chat_id, str) or not chat_id or len(chat_id) > 128:
            raise ValueError("Invalid destination chat ID.")
        if not isinstance(data, bytes) or not data or len(data) > max_bytes or max_bytes > 3 * 1024 * 1024:
            raise ValueError("File is empty or exceeds the supported size limit.")
        safe_name = str(filename or "file.bin").replace("\\\\\\\\", "/").split("/")[-1]
        safe_name = "".join(ch for ch in safe_name if ch.isalnum() or ch in "._- ")[:120].strip(" .") or "file.bin"
        media_type = str(mime_type or "application/octet-stream")[:128]

        upload_info = await self.call("requestSendFile", {"type": "File"})
        upload_data = upload_info.get("data")
        upload_url = upload_data.get("upload_url") if isinstance(upload_data, dict) else None
        parsed = urlparse(upload_url) if isinstance(upload_url, str) else None
        if parsed is None or parsed.scheme != "https" or not parsed.netloc:
            raise RubikaAPIError("Rubika did not return a valid secure upload URL.")

        boundary = "----Nexora" + uuid.uuid4().hex
        disposition_name = safe_name.replace('"', "")
        body = (
            f"--{boundary}\\r\\n"
            f'Content-Disposition: form-data; name="file"; filename="{disposition_name}"\\r\\n'
            f"Content-Type: {media_type}\\r\\n\\r\\n"
        ).encode("utf-8") + data + f"\\r\\n--{boundary}--\\r\\n".encode("ascii")

        def upload() -> dict[str, Any]:
            request = Request(
                upload_url, data=body,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.timeout) as response:
                    final_url = urlparse(response.geturl())
                    if final_url.scheme != "https":
                        raise RubikaAPIError("Rubika upload did not remain on HTTPS.")
                    raw = response.read(64 * 1024)
            except RubikaAPIError:
                raise
            except Exception:
                raise RubikaAPIError("Could not upload the file to Rubika.") from None
            try:
                result = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise RubikaAPIError("Rubika upload returned an unreadable response.") from None
            if not isinstance(result, dict):
                raise RubikaAPIError("Rubika upload returned an unexpected response.")
            if result.get("status") not in (None, "OK"):
                raise RubikaAPIError("Rubika rejected the file upload.")
            data_result = result.get("data")
            file_id = (
                data_result.get("file_id") if isinstance(data_result, dict)
                else result.get("file_id")
            )
            if not isinstance(file_id, str) or not file_id:
                raise RubrikaAPIError("Rubika upload response is missing file_id.")
            return {"file_id": file_id}

        uploaded = await asyncio.to_thread(upload)
        sent = await self.call("sendFile", {
            "chat_id": chat_id,
            "file_id": uploaded["file_id"],
        })
        result = sent.get("data")
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if not isinstance(message_id, str) or not message_id:
            raise RubikaAPIError("Rubika sendFile response is missing message_id.")
        return message_id
'''
s=rep(s,marker,method,"Rubika send_file method")
# Correct typo in sanitized exception name.
s=s.replace("raise RubrikaAPIError(", "raise RubikaAPIError(")
wr(p,s)

# Active bot runtime wires the file-send callback.
p=rt/"src/app/bot_runtime.py"
s=rd(p)
s=rep(s,'''                file_store=self.file_store,
                file_downloader=self._download_file,
            )''','''                file_store=self.file_store,
                file_downloader=self._download_file,
                file_sender=self._send_file,
            )''',"engine inject sender")
marker='''    def unload(self, bot_id: str) -> None:
'''
method='''    async def _send_file(
        self, bot_id: str, chat_id: str, filename: str, mime_type: str, data: bytes,
    ) -> str:
        client = self.clients.get(bot_id)
        if client is None:
            raise RuntimeError("No API client is registered for this bot.")
        return await client.send_file(chat_id, filename, mime_type, data)

'''
s=rep(s,marker,method+marker,"runtime send file helper")
wr(p,s)

print("FILE_SEND_RUNTIME_PATCH_OK")
