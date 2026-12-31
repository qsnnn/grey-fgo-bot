"""Stable food storage namespace, independent of per-user AI session IDs."""


def food_origin(event):
    group = event.get_group_id()
    if group:
        return f'{event.get_platform_id()}:{event.get_message_type().value}:{group}'
    return event.unified_msg_origin
