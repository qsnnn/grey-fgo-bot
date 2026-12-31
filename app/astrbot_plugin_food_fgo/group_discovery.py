"""Register QQ lifecycle events without granting new groups permission."""
from pathlib import Path
from .group_policy import GroupPolicy

def record_membership(project, group, joined):
    policy=GroupPolicy(Path(project)/'data/astrbot/group-policy.sqlite')
    policy.observe(group,enabled=False)
    if not joined:
        with policy.db() as db:
            db.execute('UPDATE groups SET enabled=0,revision=revision+1 WHERE id=?',(group,))
    return policy.group(group)
