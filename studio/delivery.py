"""Common verification points for queued, running, completed, and handed-off work."""
from .core import Problem, one, save

def validate(plan, db=None):
    if plan.get("account"):
        from . import accounts
        accounts.validate(plan, db)
    elif plan.get("legacy_snapshot"):
        from . import legacy
        legacy.validate(plan, db)
    elif one("project", plan["project"], db).get("entity")=="account":
        raise Problem("该账号需要先在分镜中核准素材和事实。",409)

def completed(plan, result, db):
    from . import accounts
    result['file_hashes']=accounts.seal_render(result['id'],db)
    save('render',result,db)
    if plan.get('account'):
        accounts.completed(plan, result, db)

