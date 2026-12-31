-- 幻暮 · 种子数据（演示题材：青霄宗 · 废柴觉醒）
-- 执行顺序：schema.sqlite.sql -> scripts/init-db.py（登记 skills/L1 规则块，算 content_fp）-> 本文件
-- judge_rule 一期 36 + P4-B1 12 + P4-B2a 20 + P4-B2b 20 + P4-B3 24 + P4-B4 17 + P4-B5 9 = 138 条（SHOT 70 / ASSET 32 / SCRIPT 23 / EPISODE 13），每条带事故来源与改法模板

INSERT OR IGNORE INTO project (id, name, topic, genre, target_sec, budget_credit)
VALUES (1001, '青霄宗·废柴觉醒', '外门弟子沈青梧受辱后觉醒上古剑脉，三日内逆转宗门大比', '修仙', 60, 600);

-- 价表（mock 默认；真实供应商同价预留）
INSERT OR IGNORE INTO price_table (provider, channel, unit, credit_per_unit, effective_from) VALUES
 ('mock-image', 'IMAGE', 'per_image', 12, '2026-12-08 00:00:00'),
 ('mock-video', 'VIDEO', 'per_clip',  19, '2026-12-08 00:00:00'),
 ('mock-audio', 'AUDIO', 'per_line',   2, '2026-12-08 00:00:00'),
 ('mock-edit',  'EDIT',  'per_film',   0, '2026-12-08 00:00:00'),
 ('gpt-image',  'IMAGE', 'per_image', 12, '2026-12-08 00:00:00'),
 ('seedance',   'VIDEO', 'per_clip',  19, '2026-12-08 00:00:00'),
 ('jimeng-image','IMAGE','per_image',  3, '2026-12-08 00:00:00'),  -- R8 实测：Seedream 5.0 Lite 2K 报价 3/张（5.5 付费 VIP 门）
 ('jimeng-video','VIDEO','per_sec',    2, '2026-12-08 00:00:00'), -- R8 实测：Seedance 1.0 Fast 720p 20 积分/10s
 ('jimeng-audio','AUDIO','per_line',   1, '2026-12-08 00:00:00'); -- R8 实测：TTS 1 积分/句（voice ls 目录音色）

-- 分镜判据 SHOT 18
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('SHOT-ONE-ACTION',        'SHOT','BLOCK','一镜三动作（转身+抓包+摔门）出片全废','拆为多镜或只保留一个主体动作'),
 ('SHOT-ADJ-DUP-ACTION',    'SHOT','BLOCK','相邻两镜重复"推门"，成片观感卡顿','后镜改为反应镜头或换动作'),
 ('SHOT-SINGLE-SUBJECT',    'SHOT','BLOCK','一镜两个主体争夺注意力，生成主体漂移','拆镜，每镜一个主体'),
 ('SHOT-SIZE-ENUM',         'SHOT','BLOCK','模型自造景别"超远景微距"解析失败','景别限定 ELS/LS/FS/MS/MCU/CU/ECU'),
 ('SHOT-CAM-ENUM',          'SHOT','BLOCK','模型自造机位 CAM7','机位限定 CAM1~CAM4'),
 ('SHOT-MOVEMENT-ENUM',     'SHOT','BLOCK','模型自造"斜俯拉摇"复合运镜','运动限定 STATIC/PAN/TILT/PUSH_IN/PULL_OUT/TRUCK/FOLLOW'),
 ('SHOT-MOVEMENT-MOTIVE',   'SHOT','BLOCK','无动机运镜导致画面无意义晃动','运动必须带动机说明（情绪推进/信息揭示/空间交代）'),
 ('SHOT-DURATION-RANGE',    'SHOT','BLOCK','单镜 2s 平台不支持 / 18s 超上限','单镜时长约束 4~15 秒，由求解器重排'),
 ('SHOT-START-END-REQUIRED','SHOT','BLOCK','缺起止态导致尾帧链断裂','起始态/结束态必填'),
 ('SHOT-PROP-HOLDER-REQUIRED','SHOT','BLOCK','道具无持有者声明导致瞬移','出镜道具必须声明持有者锚点或位置'),
 ('SHOT-LIGHT-NAMED',       'SHOT','BLOCK','光源未命名导致跨镜光向跳变','光源用命名光源（如 主光:殿门天光）'),
 ('SHOT-SCENE-ANCHOR-MATCH','SHOT','BLOCK','场景锚与镜头文本不一致，整集同一场景','镜头文本与 @SCN 锚点规格比对，不一致打回'),
 ('SHOT-ANCHOR-REGISTERED', 'SHOT','BLOCK','引用未登记锚点 @CHR_路人甲','先登记资产锚点再引用'),
 ('SHOT-GEN-UNIT-LIMIT',    'SHOT','BLOCK','生成单元超长，平台拼接失败','按生成单元上限分组'),
 ('SHOT-DIALOGUE-IN-CAPTION','SHOT','BLOCK','台词未进字幕轨，成片口型对不上','台词写入字幕时间轴'),
 ('SHOT-HAND-CLOSEUP',      'SHOT','WARN','手部特写畸形率高','非必要不用手部 ECU，改 MCU'),
 ('SHOT-RHYTHM-VARIATION',  'SHOT','WARN','全片镜长均一，节奏呆板','邻域爬山微调镜长节奏'),
 ('SHOT-TRANSITION-MOTIVE', 'SHOT','BLOCK','无动机转场跳戏','转场必须带动机（时间流逝/空间切换/情绪转折）'),
 ('SHOT-DURATION-STEP',     'SHOT','BLOCK','0.3s 奇数时长剪辑帧率错位、音画漂移','时长 0.5s 步进，求解器保证'),
 ('SHOT-CHARS-NONEMPTY',    'SHOT','BLOCK','空角色列表出片主体漂移到路人','每镜至少声明一个 @CHR 角色'),
 ('SHOT-CHARS-DUP',         'SHOT','BLOCK','角色列表重复条目，参考图权重翻倍脸崩','角色列表去重'),
 ('SHOT-SCENE-ANCHOR-FORMAT','SHOT','BLOCK','场景锚写纯文本"山门"，参考检索失败','统一 @SCN_ 前缀锚点'),
 ('SHOT-TRANSITION-FIRST-NULL','SHOT','BLOCK','首镜带转场动机，开场节奏错乱','首镜 transition 置空'),
 ('SHOT-TRANSITION-SPATIAL-IFF','SHOT','BLOCK','同场切镜标空间切换，观众误判换场','空间切换当且仅当场景锚变化'),
 ('SHOT-GENUNIT-FORMULA',   'SHOT','BLOCK','生成单元编号错乱，批参考图跨单元','genUnit=(shotNo-1)//4+1'),
 ('SHOT-ACTION-LEN',        'SHOT','WARN','动作描述超 30 字模型注意力分散','动作压缩 ≤30 字'),
 ('SHOT-STATE-LEN',         'SHOT','WARN','起止态超 40 字关键信息被淹没','起止态压缩 ≤40 字'),
 ('SHOT-LIGHT-LEN',         'SHOT','WARN','光源描述过长主光方向不明','光源 ≤20 字只留主光方向'),
 ('SHOT-SPEAKER-FORMAT',    'SHOT','WARN','说话人写纯文本名字，身份锁失效','说话人用 @CHR_ 锚点'),
 ('SHOT-HOLDER-ENUM',       'SHOT','WARN','道具持有者写"赵衡手中"账本无法解析','持有者仅 @CHR_ 锚点或"地面"');

-- P4-B2a：SHOT 30→50（10 BLOCK 结构 + 10 WARN 质量）
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('SHOT-NO-SEQ',              'SHOT','BLOCK','镜号跳号/重号，修订定位错镜','镜号=序位，连续 1..N'),
 ('SHOT-TOTAL-MATCH',         'SHOT','BLOCK','声明总时长与实加不符，成片超时','totalSec=各镜时长之和'),
 ('SHOT-COUNT-MATCH',         'SHOT','BLOCK','声明镜数与实有镜数不符','shotCount=shots 长度'),
 ('SHOT-GENUNIT-CONTIGUOUS',  'SHOT','BLOCK','生成单元编号断档，批调度漏单元','单元编号连续 1..K'),
 ('SHOT-BOARD-MODE-ENUM',     'SHOT','BLOCK','模式字段野值，下游分支走错','mode 仅 FULL/SIMPLIFIED'),
 ('SHOT-EPISODE-NO-POS',      'SHOT','BLOCK','集号 0/负数，分集归档错乱','episodeNo ≥1 整数'),
 ('SHOT-DLG-LINE-NONEMPTY',   'SHOT','BLOCK','台词空串占位，字幕轨空烧','有 dialogue 必有非空 line'),
 ('SHOT-HOLDER-KEYS-PRP',     'SHOT','BLOCK','账本键写纯文本道具名，接续失效','账本键仅 @PRP_ 锚点'),
 ('SHOT-CHARS-PREFIX',        'SHOT','BLOCK','角色写纯文本名字，身份锁失效','角色仅 @CHR_ 锚点'),
 ('SHOT-CHARS-REGISTERED-TYPE','SHOT','BLOCK','角色锚登记成 SCN，参考图取错','角色锚登记类型必须 CHR'),
 ('SHOT-STATE-DIFF',          'SHOT','WARN','起止态相同，镜头无信息增量','起止态须有可见变化'),
 ('SHOT-SIZE-VARIETY',        'SHOT','WARN','整集景别单一，视觉疲劳','FULL 口径 ≥3 种景别'),
 ('SHOT-MOV-VARIETY',         'SHOT','WARN','整集运镜单一，节奏呆板','FULL 口径 ≥2 种运镜'),
 ('SHOT-STATIC-RATIO',        'SHOT','WARN','运镜过满，观众眩晕','FULL 口径静止镜 ≥40%'),
 ('SHOT-DLG-RATIO',           'SHOT','WARN','台词过密/过疏，口播失衡','FULL 口径台词镜 15%~60%'),
 ('SHOT-CU-RATIO',            'SHOT','WARN','特写过半，空间感丢失','CU+ECU 占比 ≤50%'),
 ('SHOT-DLG-PUNCT',           'SHOT','WARN','台词无标点收尾，字幕断句错','台词以标点收尾'),
 ('SHOT-NO-4-SAME-SIZE',      'SHOT','WARN','同景别四连排，剪辑跳切感','同景别连排 <4'),
 ('SHOT-DURATION-MEAN',       'SHOT','WARN','均镜长过短/过长，节奏失衡','均镜长 4~10s'),
 ('SHOT-CAM-MIX',             'SHOT','WARN','单机位整集，视角单调','≥2 种机位');

-- P4-B2b：SHOT 50→70（10 BLOCK 卫生 + 10 WARN 调度）
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('SHOT-DLG-SPEAKER-NONEMPTY','SHOT','BLOCK','说话人空串，字幕轨无名','有 dialogue 必有非空 speaker'),
 ('SHOT-HOLDER-VAL-NONEMPTY','SHOT','BLOCK','持有者空串，道具去向不明','账本值非空'),
 ('SHOT-TRANS-STR-TYPE',      'SHOT','BLOCK','转场空串占位，剪辑分支走错','transition 为 null 或非空串'),
 ('SHOT-ACTION-NO-NEWLINE',   'SHOT','BLOCK','动作含换行，提示词注入断句','动作单行文本'),
 ('SHOT-STATE-NO-NEWLINE',    'SHOT','BLOCK','起止态含换行，首尾帧提示词断裂','起止态单行文本'),
 ('SHOT-SCENE-ANCHOR-NO-WS',  'SHOT','BLOCK','场景锚带空格，参考检索 miss','锚点无空白字符'),
 ('SHOT-CHARS-NO-WS',         'SHOT','BLOCK','角色锚带空格，身份锁 miss','角色锚无空白字符'),
 ('SHOT-DURATION-FINITE',     'SHOT','BLOCK','时长 NaN/inf，求解器与剪辑崩','时长为有限数值'),
 ('SHOT-SHOTNO-INT',          'SHOT','BLOCK','镜号浮点/字符串，排序错乱','镜号为整数'),
 ('SHOT-GENUNIT-INT',         'SHOT','BLOCK','单元号浮点，批调度键错','genUnit 为整数'),
 ('SHOT-SCENE-BALANCE',       'SHOT','WARN','单场占比过高压垮其他场','多场时最大场占比 ≤70%'),
 ('SHOT-OPEN-SIZE',           'SHOT','WARN','开场特写缺空间交代，观众迷失','FULL 首镜用 ELS/LS/FS/MS'),
 ('SHOT-CLOSE-NOT-ELS',       'SHOT','WARN','大远景收尾情绪散掉','尾镜不用 ELS'),
 ('SHOT-PUSHIN-MOTIVE',       'SHOT','WARN','推镜用于空间交代，动机错配','PUSH_IN 动机=情绪推进'),
 ('SHOT-CU-SUBJECT-SINGLE',   'SHOT','WARN','特写塞多人，主体不明','CU/ECU 主体 ≤2 人'),
 ('SHOT-NO-ADJ-SAME-CAM',     'SHOT','WARN','同场同机位同景别相邻，跳切感','FULL 口径同场相邻镜机位或景别须变化'),
 ('SHOT-TRANS-EMO-RATIO',     'SHOT','WARN','转场全是空间切换，情绪断线','FULL 口径情绪转折 ≥50%'),
 ('SHOT-MS-RATIO',            'SHOT','WARN','中全景过少，空间交代不足','FULL 口径 MS+FS 占比 ≥20%'),
 ('SHOT-DURATION-SPREAD',     'SHOT','WARN','镜长极差过大，节奏失控','镜长极差 ≤6s'),
 ('SHOT-SCENE-CONTIGUOUS',    'SHOT','WARN','场景 A-B-A 回跳，空间混乱','场景块连续不回头');

-- 资产判据 ASSET 8
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('ASSET-CHR-TRIVIEW',      'ASSET','BLOCK','角色缺三视图，侧背面无参考换脸','补 FRONT/SIDE/BACK 三视图并登记'),
 ('ASSET-IDENTITY-LOCK',    'ASSET','BLOCK','未带身份锁出图，配角换发型','出图携带 锚点+标志特征+发型'),
 ('ASSET-SCN-CONSISTENT',   'ASSET','BLOCK','场景沿用第一镜，整集报废','场景锚一致性比对，不一致 fail-closed'),
 ('ASSET-PROP-LEDGER-CONT', 'ASSET','BLOCK','上一镜手中下一镜桌面，道具瞬移','三态账本逐镜接续，断裂打回'),
 ('ASSET-FACE-COS-THRESH',  'ASSET','BLOCK','换脸镜头流到成片才发现','余弦相似度低于阈值标红重出'),
 ('ASSET-NO-FACE-UNVERIFIED','ASSET','BLOCK','检不出脸被误判通过','无脸走"无法验证"分支，不得假通过'),
 ('ASSET-OUTFIT-CONT',      'ASSET','BLOCK','跨镜换装','服装纳入身份锁与 VLM 复核'),
 ('ASSET-LIGHT-CONT',       'ASSET','WARN','跨镜光向跳变','命名光源跨镜延续');

-- P4-B3：ASSET 8→32（14 BLOCK 登记卫生 + 10 WARN 登记质量）
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('ASSET-ANCHOR-TYPE-ENUM',   'ASSET','BLOCK','锚点类型野值，参考检索分支错','类型仅 CHR/SCN/PRP'),
 ('ASSET-ANCHOR-PREFIX-MATCH','ASSET','BLOCK','类型与锚点前缀错配，身份锁取错图','前缀与类型一致 @CHR_/@SCN_/@PRP_'),
 ('ASSET-ANCHOR-CODE-NO-WS',  'ASSET','BLOCK','锚点带空格，提示词注入断锚','锚点无空白字符'),
 ('ASSET-ANCHOR-CODE-UNIQUE', 'ASSET','BLOCK','同码重复登记，参考图权重翻倍','项目内锚点码唯一'),
 ('ASSET-SPEC-NONEMPTY',      'ASSET','BLOCK','spec 空串，出图无主体描述','spec 非空'),
 ('ASSET-SPEC-TRIM',          'ASSET','BLOCK','spec 首尾空白，指纹对齐漂移','spec 去首尾空白'),
 ('ASSET-NO-PLACEHOLDER',     'ASSET','BLOCK','spec/锁留"待定"占位流到出图','不得含 待定/TODO/占位'),
 ('ASSET-TRIVIEW-REF-NONEMPTY','ASSET','BLOCK','参考图引用空串，身份度量取空图','image_ref 非空'),
 ('ASSET-TRIVIEW-REF-PATH',   'ASSET','BLOCK','参考图引用非路径，读图失败','image_ref 为含 / 的无空白路径'),
 ('ASSET-REF-ONLY-CHR',       'ASSET','BLOCK','场景/道具挂人脸视图，度量错贴','参考图仅挂 CHR 锚点'),
 ('ASSET-SCN-PRP-LOCK-OFF',   'ASSET','BLOCK','非角色开锁，身份度量空转','SCN/PRP lock_enabled=0'),
 ('ASSET-TRIVIEW-ANCHOR-ACTIVE','ASSET','BLOCK','参考图挂已删锚点，孤儿图误用','参考图均挂活跃锚点'),
 ('ASSET-CHR-EXISTS',         'ASSET','BLOCK','项目无角色锚点，出图无主体','至少 1 个 CHR'),
 ('ASSET-SCN-EXISTS',         'ASSET','BLOCK','项目无场景锚点，空间无参考','至少 1 个 SCN'),
 ('ASSET-SPEC-LEN',           'ASSET','WARN','spec 超 200 字注意力分散','spec ≤200 字'),
 ('ASSET-LOCK-LEN',           'ASSET','WARN','身份锁超 200 字注入稀释','lock ≤200 字'),
 ('ASSET-CHR-SPEC-OUTFIT',    'ASSET','WARN','角色 spec 缺服装，跨镜换装','长 spec 含 袍/衣/衫/裙'),
 ('ASSET-SCN-SPEC-LIGHT',     'ASSET','WARN','场景 spec 缺光源，光向跳变','长 spec 含光源描述'),
 ('ASSET-LOCK-MARKS',         'ASSET','WARN','JSON 锁 marks 空，标志特征丢失','marks 非空列表'),
 ('ASSET-LOCK-HAIR',          'ASSET','WARN','JSON 锁 hair 空，发型漂移','hair 非空'),
 ('ASSET-SPEC-NO-META',       'ASSET','WARN','spec 泄漏提示词元数据','spec 不得含 提示词/prompt/模型指令'),
 ('ASSET-SPEC-DISTINCT',      'ASSET','WARN','两锚点同 spec，主体混淆','spec 项目内互异'),
 ('ASSET-ANCHOR-COUNT-MIN',   'ASSET','WARN','锚点过少，世界不完整','活跃锚点 ≥5'),
 ('ASSET-TRIVIEW-VIEW-ENUM',  'ASSET','WARN','视图野值，三视图检索 miss','视图仅 FRONT/SIDE/BACK');

-- 剧本判据 SCRIPT 6
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('SCRIPT-SCENE-ANCHOR',    'SCRIPT','BLOCK','场次无场景锚，分镜无从引用','每场标注 @SCN 锚点'),
 ('SCRIPT-CHAR-REGISTERED', 'SCRIPT','BLOCK','出场角色未登记','出场角色全部用 @CHR 锚点'),
 ('SCRIPT-ONE-BEAT-PER-SCENE','SCRIPT','BLOCK','一场塞三个节拍，拆镜爆炸','一场一个核心节拍'),
 ('SCRIPT-DIALOGUE-LEN',    'SCRIPT','BLOCK','单句台词超字幕承载','单句 ≤ 22 字，长句拆短句'),
 ('SCRIPT-NO-META-LEAK',    'SCRIPT','BLOCK','把提示词元数据写进正文','正文不得出现创作指令/元数据'),
 ('SCRIPT-REVERSAL-POSITION','SCRIPT','WARN','反转太早，后段乏力','反转位建议后 1/3');

-- P4-B4：SCRIPT 6→23（10 BLOCK 结构 + 7 WARN 质量）
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('SCRIPT-SCENE-NO-SEQ',      'SCRIPT','BLOCK','场号跳号，分镜配额错场','sceneNo=序位连续 1..N'),
 ('SCRIPT-SCENE-ANCHOR-FORMAT','SCRIPT','BLOCK','场景锚纯文本，参考检索 miss','统一 @SCN_ 前缀'),
 ('SCRIPT-CHARS-PREFIX',      'SCRIPT','BLOCK','角色纯文本名字，身份锁失效','chars 非空且全 @CHR_ 锚点'),
 ('SCRIPT-CHARS-REGISTERED-TYPE','SCRIPT','BLOCK','角色锚登记成 SCN，参考取错','chars 登记类型必须 CHR'),
 ('SCRIPT-DIALOGUE-SPEAKER-IN-CHARS','SCRIPT','BLOCK','说话人不在场，口型错贴','speaker ∈ 本场 chars'),
 ('SCRIPT-DIALOGUE-NONEMPTY', 'SCRIPT','BLOCK','台词空串，字幕轨空烧','有 dialogue 必有非空 line'),
 ('SCRIPT-STATE-NONEMPTY',    'SCRIPT','BLOCK','起止态缺失，首尾帧无提示','起止态非空'),
 ('SCRIPT-STATE-DIFF',        'SCRIPT','BLOCK','起止态相同，场无信息增量','startState ≠ endState'),
 ('SCRIPT-HOLDER-KEYS-PRP',   'SCRIPT','BLOCK','账本键纯文本，接续失效','账本键仅 @PRP_ 锚点'),
 ('SCRIPT-HOLDER-VAL-ENUM',   'SCRIPT','BLOCK','持有者写"手中"，账本无法解析','值仅 @CHR_ 锚点或"地面"'),
 ('SCRIPT-LOGLINE-LEN',       'SCRIPT','WARN','logline 超 60 字卖点稀释','logline ≤60 字'),
 ('SCRIPT-TITLE-LEN',         'SCRIPT','WARN','标题空/超 30 字封面放不下','标题非空 ≤30 字'),
 ('SCRIPT-BEAT-DISTINCT',     'SCRIPT','WARN','两场同节拍，剧情原地踏步','场间节拍互异'),
 ('SCRIPT-SCENE-COUNT',       'SCRIPT','WARN','场数过少/过多，节奏失衡','2~8 场'),
 ('SCRIPT-DIALOGUE-COVER',    'SCRIPT','WARN','台词场过半不足，口播失衡','台词场占比 ≥50%'),
 ('SCRIPT-ACTION-LEN',        'SCRIPT','WARN','场动作超 30 字拆镜爆炸','action ≤30 字'),
 ('SCRIPT-REVERSAL-LAST-THIRD','SCRIPT','WARN','反转不在后 1/3，后段乏力','反转场位 ≥2N/3');

-- 分集判据 EPISODE 4
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('EP-TOTAL-DURATION',      'EPISODE','BLOCK','要 60s 实际 52s/71s','合计严格等于目标，由求解器保证'),
 ('EP-SHOT-COUNT-RANGE',    'EPISODE','BLOCK','镜头数 8 或 27 超出可生成范围','12~20 镜'),
 ('EP-HOOK-FIRST-SHOT',     'EPISODE','BLOCK','首镜无钩子划走率高','首镜 3 秒内给冲突/悬念'),
 ('EP-CLIFFHANGER-LAST',    'EPISODE','WARN','尾镜无悬念，续看率低','尾镜留钩子');

-- P4-B5：EPISODE 4→13（2 BLOCK 结构 + 7 WARN 节奏/收尾）
INSERT OR IGNORE INTO judge_rule (rule_code, scope, severity, incident_ref, fix_hint) VALUES
 ('EP-TARGET-POS',            'EPISODE','BLOCK','目标时长 0/负/与声明不符','targetSec>0 且 totalSec=targetSec'),
 ('EP-TRANS-COUNT',           'EPISODE','BLOCK','非首镜缺转场动机，剪辑分支错','转场数=镜数-1'),
 ('EP-DURATION-BUDGET',       'EPISODE','WARN','单集超 180s 成本与完播失衡','单集 ≤180s'),
 ('EP-SHOT-DENSITY',          'EPISODE','WARN','镜/秒过密或过疏','FULL 口径 0.15~0.5 镜/秒'),
 ('EP-SCENE-COVER',           'EPISODE','WARN','整集单场景，空间单调','FULL 口径 ≥2 场景'),
 ('EP-HOOK-DURATION',         'EPISODE','WARN','开场镜过长钩子迟到','FULL 首镜 ≤6s'),
 ('EP-LAST-SIZE',             'EPISODE','WARN','大远景收尾情绪散掉','FULL 尾镜不用 ELS/LS'),
 ('EP-UNIT-DURATION',         'EPISODE','WARN','生成单元超 30s 批渲染超时','单元合计 ≤30s'),
 ('EP-DLG-SPEAKER-REGISTERED','EPISODE','WARN','说话人未登记 CHR，口型错贴','说话人锚点登记类型 CHR');

-- 任务类型绑定（block_id 由 init-db.py 登记后按编码取）
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 1, 12000 FROM skill_block WHERE block_code='shot-one-action';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 1, 12000 FROM skill_block WHERE block_code='camera-motivation';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 1, 12000 FROM skill_block WHERE block_code='duration-rhythm';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='prop-continuity';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='lighting-named-source';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='transition-motivation';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 1, 8000 FROM skill_block WHERE block_code='dialogue-caption';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='prop-continuity';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 1, 8000 FROM skill_block WHERE block_code='identity-lock';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 1, 8000 FROM skill_block WHERE block_code='prop-continuity';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 0, 8000 FROM skill_block WHERE block_code='lighting-named-source';

-- P5：规则块 8→28，新 20 块绑定（storyboard +10 / script +6 / asset +4；required 默认 0，候选按优先级装配）
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='establishing-shot';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='eyeline-match';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='shot-size-progression';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='screen-direction';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='cut-on-action';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='closeup-motivation';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='scene-geography';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='insert-shot-purpose';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='dialogue-shot-coverage';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'storyboard', id, 0, 12000 FROM skill_block WHERE block_code='continuity-wardrobe';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='beat-structure';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='scene-goal-conflict';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='cliffhanger-hook';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='character-voice';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='exposition-rule';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'script', id, 0, 8000 FROM skill_block WHERE block_code='script-duration-budget';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 0, 8000 FROM skill_block WHERE block_code='tri-view-reference';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 0, 8000 FROM skill_block WHERE block_code='scene-anchor-consistency';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 0, 8000 FROM skill_block WHERE block_code='prop-anchor-registry';
INSERT INTO task_type_binding (task_type, block_id, required, budget_chars)
SELECT 'asset', id, 0, 8000 FROM skill_block WHERE block_code='negative-prompt-hygiene';

-- 演示资产锚点（青霄宗）
INSERT OR IGNORE INTO asset_anchor (project_id, anchor_code, anchor_type, identity_lock, lock_enabled, spec_text) VALUES
 (1001, '@CHR_沈青梧', 'CHR', '{"marks":["左腕旧剑伤"],"hair":"束发木簪"}', 1, '17岁外门弟子，粗布灰袍打补丁，眉眼倔强，左腕旧剑伤，束发木簪'),
 (1001, '@CHR_赵衡',   'CHR', '{"marks":["金线滚边"],"hair":"高冠"}',       1, '内门首席，锦缎白袍金线滚边，傲慢薄唇，佩玉高冠'),
 (1001, '@CHR_长老',   'CHR', '{"marks":["白眉垂肩"],"hair":"白发"}',       1, '执法长老，玄色道袍，白眉垂肩，手持戒尺'),
 (1001, '@SCN_山门',   'SCN', NULL, 0, '青霄宗山门，千级石阶，云雾缭绕，晨光自东'),
 (1001, '@SCN_大殿',   'SCN', NULL, 0, '宗门大殿，巨柱青铜灯，天光自殿门斜入'),
 (1001, '@PRP_玄铁令', 'PRP', NULL, 0, '巴掌大黑铁令牌，正面刻"霄"字，边角磨损'),
 (1001, '@PRP_断剑',   'PRP', NULL, 0, '沈青梧亡父遗物，剑身断裂三分之一，布条缠柄'),
 (1001, '@PRP_佩剑',   'PRP', NULL, 0, '赵衡佩剑，鎏金剑鞘，穗子鲜红');