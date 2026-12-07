from . import echo

# task_type -> handler；R2 起逐个替换为真实子图（market/story/storyboard/asset/media）
ROUTES = {
    "echo": echo.run,
}