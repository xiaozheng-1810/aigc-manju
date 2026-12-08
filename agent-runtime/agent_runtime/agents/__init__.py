from .. import evalops, skills
from . import asset, echo, market, noop, story, storyboard


def _with_assembly(fn):
    """R6-6：内容子图回执附带装配 manifest（Java 落 assembly_log 系统指纹）；md 现读热生效。"""

    def wrap(task):
        r = fn(task)
        fam = skills.family_of(task.taskType)
        if fam and r.status == "ok":
            r.assemblyManifest = skills.manifest_of(skills.assemble(fam))
        return r

    return wrap


# task_type -> handler（R2：市场/故事/分镜/资产 mock 子图；media.* 由 Java MediaService 直连网关）
ROUTES = {
    "echo": echo.run,
    "noop": noop.run,
    "market.research": market.run,
    "market.report": market.run,
    "story.premise": _with_assembly(story.run),
    "story.characters": _with_assembly(story.run),
    "story.outline": _with_assembly(story.run),
    "story.script": _with_assembly(story.run),
    "storyboard.compile": _with_assembly(storyboard.run),
    "storyboard.judge": _with_assembly(storyboard.run),
    "storyboard.revise": _with_assembly(storyboard.run),
    "asset.register": _with_assembly(asset.run),
    "skills.assemble": skills.agent_assemble,
    "eval.case": evalops.agent_case,
    "eval.judge": evalops.agent_judge,
}