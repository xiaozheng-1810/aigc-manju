"""故事阶段 mock Agent：梗概 / 人物小传 / 分集大纲 / 剧本（确定性，青霄宗演示题材）。
剧本结构：一场一节拍、台词≤22字、全部引用已登记锚点 —— 供分镜编译与判据消费。"""
from __future__ import annotations

from .. import judge
from ..envelope import Artifact, JudgeReport, ResultEnvelope, TaskEnvelope
from ..llm import chat_json

SCRIPT = {
    "title": "青霄宗·废柴觉醒 第1集",
    "episodeNo": 1,
    "logline": "外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比一击夺回玄铁令",
    "scenes": [
        {
            "sceneNo": 1, "sceneAnchor": "@SCN_山门",
            "chars": ["@CHR_沈青梧", "@CHR_赵衡"],
            "beat": "受辱",
            "action": "赵衡夺走沈青梧的玄铁令",
            "startState": "沈青梧立于山门石阶，双手捧玄铁令",
            "endState": "赵衡手持玄铁令，沈青梧垂手",
            "propHolder": {"@PRP_玄铁令": "@CHR_赵衡"},
            "dialogue": {"speaker": "@CHR_赵衡", "line": "杂役也配拿玄铁令？"},
        },
        {
            "sceneNo": 2, "sceneAnchor": "@SCN_山门",
            "chars": ["@CHR_沈青梧"],
            "beat": "觉醒",
            "action": "沈青梧握紧断剑",
            "startState": "沈青梧垂手立于石阶，断剑负于背后",
            "endState": "沈青梧右手握紧断剑，剑身微光",
            "propHolder": {"@PRP_断剑": "@CHR_沈青梧"},
            "dialogue": {"speaker": "@CHR_沈青梧", "line": "三日后大比，我亲手拿回来。"},
        },
        {
            "sceneNo": 3, "sceneAnchor": "@SCN_大殿",
            "chars": ["@CHR_沈青梧", "@CHR_赵衡", "@CHR_长老"],
            "beat": "打脸",
            "action": "沈青梧一剑击落赵衡佩剑",
            "startState": "大殿比试台，赵衡持佩剑，沈青梧持断剑",
            "endState": "赵衡佩剑落地，沈青梧收剑，长老举玄铁令",
            "propHolder": {"@PRP_玄铁令": "@CHR_沈青梧", "@PRP_佩剑": "地面"},
            "dialogue": {"speaker": "@CHR_长老", "line": "玄铁令，今日起归沈青梧。"},
        },
    ],
}

CHARACTERS = [
    {"anchor": "@CHR_沈青梧", "bio": "17岁外门弟子，亡父遗物断剑随身，左腕旧剑伤，倔强寡言，觉醒上古剑脉"},
    {"anchor": "@CHR_赵衡", "bio": "内门首席，锦袍金线，傲慢薄唇，佩剑鎏金，视杂役如草芥"},
    {"anchor": "@CHR_长老", "bio": "执法长老，白眉垂肩，持戒尺，只认宗门规矩与实力"},
]


def run(task: TaskEnvelope) -> ResultEnvelope:
    key = task.stepKey
    if key == "story.premise":
        content, art = chat_json("story", "premise", {
            "synopsis": "青霄宗外门弟子沈青梧被内门首席赵衡当众夺走亡父留下的玄铁令。受辱之夜他握紧断剑，"
                        "上古剑脉觉醒。三日后的宗门大比，他一剑击落赵衡佩剑，在长老见证下夺回玄铁令。",
            "theme": "废柴觉醒 / 信物夺回", "hook": "首镜3秒受辱冲突", "reversalPosition": "后1/3",
        }, task.runNo, key), "premise"
    elif key == "story.characters":
        content, art = chat_json("story", "characters", {"characters": CHARACTERS}, task.runNo, key), "characters"
    elif key == "story.outline":
        content, art = chat_json("story", "outline", {
            "episodeNo": 1,
            "beats": [
                {"no": 1, "name": "受辱", "summary": "山门石阶，赵衡夺令羞辱"},
                {"no": 2, "name": "觉醒", "summary": "握断剑立誓，剑脉觉醒"},
                {"no": 3, "name": "打脸", "summary": "大比一剑夺回玄铁令"},
            ],
        }, task.runNo, key), "outline"
    elif key == "story.script":
        content, art = chat_json("story", "script", SCRIPT, task.runNo, key), "script"
        report = judge.judge_script(content, int(task.payload.get("projectId", 1001)))
        blocking = judge.blocking_failed(report)
        if blocking:
            return ResultEnvelope(taskId=task.taskId, status="insufficient_evidence",
                                  error={"code": "SCRIPT_JUDGE_RED",
                                         "message": "; ".join(f"{i.rule}:{i.detail}" for i in blocking[:5])},
                                  judgeReport=report)
        return ResultEnvelope(
            taskId=task.taskId, status="ok",
            artifacts=[Artifact(artifactType=art, refUri=f"ref://{art}/{task.runNo}/{key}", content=content)],
            judgeReport=report,
        )
    else:
        return ResultEnvelope(taskId=task.taskId, status="failed",
                              error={"code": "UNKNOWN_STEP", "message": key})
    return ResultEnvelope(
        taskId=task.taskId, status="ok",
        artifacts=[Artifact(artifactType=art, refUri=f"ref://{art}/{task.runNo}/{key}", content=content)],
        judgeReport=JudgeReport(total=0, failed=0, items=[]),
    )