from pathlib import Path
p=Path(r"D:\Rubika Bot Builder\src\engine\runtime.py")
s=p.read_text(encoding="utf-8-sig")
old='''        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            button_id=button_id,
            variables=variables,
            user_variables=user_variables,
            incoming_file_id=incoming_file_id,
            incoming_file_name=incoming_file_name,
            incoming_mime_type=incoming_mime_type,
        )

        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
            try:
                user_variables = await asyncio.to_thread(
                    self.conversation_store.load_user, definition.bot_id, sender_id
                )
            except Exception as exc:
                logger.warning("Could not load user state (%s)", type(exc).__name__)

'''
new='''        user_variables: dict[str, Any] = {}
        if sender_id and self.conversation_store is not None:
            try:
                user_variables = await asyncio.to_thread(
                    self.conversation_store.load_user, definition.bot_id, sender_id
                )
            except Exception as exc:
                logger.warning("Could not load user state (%s)", type(exc).__name__)

        context = ExecutionContext(
            bot_id=definition.bot_id,
            chat_id=chat_id,
            message_text=message_text,
            sender_id=sender_id,
            message_id=message_id,
            button_id=button_id,
            variables=variables,
            user_variables=user_variables,
            incoming_file_id=incoming_file_id,
            incoming_file_name=incoming_file_name,
            incoming_mime_type=incoming_mime_type,
        )

'''
assert old in s
p.write_text(s.replace(old,new,1),encoding="utf-8")
print("USER_STATE_INIT_ORDER_FIXED")
