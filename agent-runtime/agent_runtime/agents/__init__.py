from . import asset, echo, market, noop, story, storyboard

# task_type -> handler（R2：市场/故事/分镜/资产 mock 子图；media.* 由 Java MediaService 直连网关）
ROUTES = {
    "echo": echo.run,
    "noop": noop.run,
    "market.research": market.run,
    "market.report": market.run,
    "story.premise": story.run,
    "story.characters": story.run,
    "story.outline": story.run,
    "story.script": story.run,
    "storyboard.compile": storyboard.run,
    "storyboard.judge": storyboard.run,
    "storyboard.revise": storyboard.run,
    "asset.register": asset.run,
}