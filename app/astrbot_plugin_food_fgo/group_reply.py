"""Attach the originating QQ group message to every reply in that event."""
import re


def decorate_group_reply(payload, text, reference, sender):
    if payload.get('message_reference'):
        return text
    if reference:
        payload['message_reference'] = {'message_id':reference,'ignore_get_message_error':True}
        return text
    # Some group event variants omit msg_idx. Identify the recipient in the
    # same message instead of inventing a reference ID or sending extra bubbles.
    sender=str(sender or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',sender):
        return text
    mention=f'<qqbot-at-user id="{sender}" />'
    if mention in (text or ''):
        return text
    text=mention+' '+(text or '')
    if payload.get('markdown'):
        payload['markdown']={**payload['markdown'],'content':text}
    else:
        payload['content']=text
    return text
