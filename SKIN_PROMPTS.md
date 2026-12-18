# 咕咕嘎嘎视频桌宠（GogaPet）皮肤视频生成提示词手册

本文档整理了为 **GogaPet** 扩展新皮肤所需的全套 AI 生图与图生视频提示词，严格对齐 [src/video_pet.py](src/video_pet.py) 的状态机衔接规则（`Pose OUT ↔ Pose IN`、`bridge_end = 16`）与后期 BiRefNet / 3D 鼠标抠图要求。

---

## 一、生成前统一规范（决定换状态是否丝滑）

1. **同一套皮肤必须共用同一张「基准首帧图」**：
   - 4 段视频（`typing` / `mouse` / `slam` / `idle`）全部使用**图生视频（Image-to-Video）**，并上传**同一张首帧参考图**。
   - 首帧图要求：**1:1 正方形构图**（建议 `720×720` 或更高）、正面平视固定机位、人物双手自然轻搭在键盘左右两侧边缘（`Pose OUT`）、键盘横向居中、白色鼠标位于右侧。
2. **统一参数设置**（可灵 / 即梦 / Runway / 通义万相等）：
   - **画面比例**：`1:1`（切记统一为正方形，避免混入 9:16 竖屏导致二次裁切）
   - **视频时长**：`5 秒`（`slam.mp4` 后期由脚本剪裁并加速至 ~1.4 秒）
   - **镜头控制**：`固定镜头 / 无运镜`（关闭所有推拉摇移与缩放，防止画面缓慢拉远）
   - **背景建议**：纯白/极浅中性无影棚背景；如果新皮肤衣服本身为纯白色，可先将背景与桌面替换为**纯绿幕（`#00FF00`）**或**纯品红幕（`#FF00FF`）**，后期抠图更省心。

---

## 二、前置步骤：皮肤「基准首帧图」换装提示词

如果还没有新皮肤的首帧图，可上传现有皮肤（如小猪/小熊/圣诞装）的第 0 帧基准图，配合以下提示词生成换装后的新首帧图：

```text
完全保持原图的1:1正方形构图、正面平视机位、人物脸部五官与萌娃神态、双手轻搭在白色键盘左右两侧边缘的姿势、白色键盘与右侧白色鼠标的位置和形状，以及干净纯白无影棚背景完全不变。
只将人物身上的服装和帽子替换为：【在此填写新皮肤，例如：明黄色小黄鸭毛绒连帽连体衣，帽子上有立体橘色鸭嘴和小眼睛，胸前有白色绒毛肚子】。
服装材质为真实细腻的针织/毛绒质感，袖口自然贴合手腕，光影柔和自然与原图一致，高清写实摄影风格，画面干净无多余杂物、无文字水印。
```

---

## 三、四个核心视频生成提示词

### 1. 打字视频 — `typing.mp4`（必做）

> **状态机契约**：前 `~0.7 秒`（约第 0～16 帧）作为双手从键盘两侧收进中央的过渡桥段（`enter_typing` / `retract_to_out`）；`0.7 秒` 后双手须全程保持在键盘中央连续敲击，**不要退回两侧或跑去摸鼠标**，方便程序往复无缝循环。

#### 中文提示词
```text
固定三脚架正面平视机位，镜头完全静止，无任何推拉、缩放或晃动。纯色摄影棚背景和柔和均匀的打光全程完全不变，人物五官、服装、头饰、桌面上的白色键盘和右侧白色鼠标保持原样且位置绝对静止。
动作时间轴：
0秒至0.7秒：人物从首帧的起始姿势（双手搭在键盘两侧）自然抬起双手，平稳移动到键盘中央按键区域上方准备打字。
0.7秒至5秒：双手始终停留在键盘中央区域，左右手和十指高频、轻快、交替地疯狂敲击键盘按键，动作连贯有力且富有节奏感；身体与头部伴随打字节奏有极轻微的自然晃动，眼神专注看着键盘并自然眨眼。
严格约束：0.7秒之后双手全程保持在键盘中央持续打字，不要将手收回两侧，不要离开键盘，不要去碰右侧鼠标；键盘和鼠标牢牢固定在桌面上不移动不变形；画面干净无文字、无水印、无新增物体。
```

#### English Prompt
```text
Locked static tripod camera, straight-on eye-level medium close-up, zero camera movement, no zoom, no pan, no shake. Keep the uniform studio background, soft even lighting, the character's exact face, outfit, hat details, and the stationary white keyboard and white mouse on the desk completely unchanged.
Motion timeline:
0.0s to 0.7s: Starting seamlessly from the first frame with hands resting on both outer edges of the keyboard, the character smoothly lifts and moves both hands inward over the center of the keyboard.
0.7s to 5.0s: Both hands stay continuously over the center keys, typing rapidly and energetically with alternating left and right hands and lively finger taps; subtle natural body bobbing and occasional blinking while looking intently down at the keyboard.
Strict constraints: After 0.7s, keep both hands typing over the center of the keyboard until the very end—do NOT pull hands back to the sides or reach for the mouse. The keyboard and mouse remain completely fixed on the desk without sliding or morphing. Clean frame, no text, no watermark, no extra objects.
```

---

### 2. 滑动鼠标视频 — `mouse.mp4`（必做）

> **状态机契约**：从 `Pose OUT` 起始，左手保持原位，右手自然移到右侧鼠标上小幅滑动并轻点；**鼠标不可滑出右边缘**，且镜头严格锁死不能缓慢拉远。

#### 中文提示词
```text
固定三脚架正面平视机位，镜头完全静止，无任何推拉、缩放或晃动。纯色摄影棚背景、柔和均匀光照、人物外貌、服装与桌面上的白色键盘位置全程完全不变。
动作描述：从首帧姿势自然衔接，右手始终安静轻搭在键盘左侧边缘保持几乎不动；左手顺滑地移向白色鼠标并自然握住，接着带动鼠标在桌面右侧小范围平稳地左右滑动、画小圈，并穿插一两次食指轻点鼠标左键的动作。人物眼神轻微看向屏幕/右下方，自然眨眼，上半身保持平稳仅有极轻微的呼吸与随手部轻微联动。
严格约束：白色鼠标始终在画面安全范围内小幅移动，严禁移出画面右侧边缘；镜头严禁缓慢拉远或位移；键盘绝对静止不动；左手不乱动；背景纯色无变化，无文字无水印。
```

#### English Prompt
```text
Locked static tripod camera, straight-on eye-level shot, zero camera movement, no zoom, no pan. Keep the uniform studio background, soft even lighting, character appearance, outfit, and the white keyboard completely stationary.
Motion: Starting smoothly from the first frame, the left hand stays calmly resting on the left edge of the keyboard without moving away. The right hand glides naturally onto the white wireless mouse on the right side, gripping it and gently moving the mouse side-to-side and in small smooth circles while lightly clicking the left mouse button once or twice. The character blinks naturally with subtle attentive gaze shifts and gentle breathing.
Strict constraints: Keep the right hand and mouse well inside the right edge of the frame at all times (never clipped off-screen). Zero camera zoom-out or drift. The keyboard stays completely fixed and motionless. Clean background, no text, no watermark, no extra props.
```

---

### 3. 回车拍桌视频 — `slam.mp4`（必做）

> **状态机契约**：起势干净 → 高举双手（握拳或张掌，鼓嘴生气/用力表情）→ 短暂停顿蓄力 → 干脆利落重拍键盘 → 双手停稳在键盘中央（`Pose IN`）或两侧（`Pose OUT`）。**键盘牢牢留在桌上不抬起**，避免变形且抠图最稳。

#### 中文提示词
```text
固定三脚架正面平视机位，镜头完全静止，无任何推拉、缩放或晃动。纯色摄影棚背景、均匀打光、人物服装与头饰全程保持一致，桌面上的白色键盘和右侧白色鼠标牢牢贴在桌面上，严禁被抬起或移位。
动作时间轴（干脆利落的拍桌动作）：
0秒至0.5秒：从首帧姿势开始，人物突然鼓起劲，双手同步快速高高举起到胸前至脸颊两侧高度，小手半握拳或张开，露出认真鼓嘴或兴奋用力的可爱表情。
0.5秒至1.2秒：在最高点短暂停顿蓄力一瞬，随即双手干脆利落地全力向下重重拍打在键盘中央/桌面上，拍下瞬间有清晰的冲击感和身体轻微前倾下压的反震。
1.2秒至结尾：拍下后双手自然停稳在键盘上（或顺势放回键盘两侧边缘），肩膀和身体轻微回弹并迅速恢复平静稳定姿态。
严格约束：键盘和鼠标全程稳固在桌面原位，绝不飞起、不弯曲、不变形；背景纯色完全静止，无文字、无特效贴纸、无水印。
```

#### English Prompt
```text
Locked static tripod camera, straight-on eye-level shot, zero camera movement, no zoom, no pan. Keep the uniform studio background, soft even lighting, and exact outfit unchanged. The white keyboard and white mouse stay firmly planted on the desk at all times—never lifted or deformed.
Motion timeline (crisp, punchy desk-slam):
0.0s to 0.5s: Starting from the first frame, the character suddenly raises both hands high up to chest/cheek level in an energetic wind-up, with a cute determined or excited expression.
0.5s to 1.2s: Brief energetic pause at the peak, then both hands slam straight down forcefully onto the keyboard/desk with a clear, punchy impact and slight upper-body recoil.
1.2s to end: Hands settle steadily on the keyboard (or smoothly rest back onto the keyboard edges) as the shoulders and head gently rebound back to a calm stable posture.
Strict constraints: Keyboard and mouse remain firmly fixed on the desk with zero distortion. Clean static studio background, no cartoon effects, no text, no watermark.
```

---

### 4. 待机发呆视频 — `idle.mp4`（选做）

> **状态机契约**：双手全程轻搭在键盘两侧不动（严格保持 `Pose OUT`），仅做自然呼吸、眨眼与极其轻微的微动，适合首尾往复循环（ping-pong）。如想节省生成额度，也可省略并从其他视频开头截取平静帧。

#### 中文提示词
```text
固定三脚架正面平视机位，镜头完全静止，无推拉缩放。纯色摄影棚背景、光照、人物服装以及桌面上的白色键盘和鼠标位置全程绝对静止。
动作描述：人物全程保持首帧的安静坐姿，双手始终轻搭在键盘左右两侧边缘完全不移动。仅表现极其轻柔自然的胸腔呼吸起伏、自然眨眼1至2次、头部和眼睛极其轻微地放松微动，呈现呆萌安静的待机发呆状态。动作幅度和缓对称，适合循环播放。背景严禁出现椅子靠背或其他新增物体，无文字、无水印。
```

#### English Prompt
```text
Locked static tripod camera, straight-on eye-level shot, zero camera movement, no zoom. Keep the uniform studio background, soft lighting, character outfit, keyboard, and mouse completely stationary.
Motion: The character stays calmly in the exact starting posture with both hands resting quietly on the left and right edges of the keyboard without lifting or moving them. Only very gentle natural breathing, 1 to 2 natural eye blinks, and subtle relaxed micro-movements of the head and gaze in an adorable idle resting state. Smooth, subtle motion ideal for seamless looping. Do not add any chair back or extra objects behind the character. No text, no watermark.
```

---

### 5. 摸头互动视频 — `pet.mp4`（选做，自动升级摸头表情）

> **状态机契约**：从同一张 `Pose OUT` 基准首帧起始，双手始终安静轻搭在键盘两侧不动；人物露出**幸福眯眯眼笑、脸颊微红、脑袋轻轻微微蹭向屏幕上方并轻柔左右摇晃**的享受表情。画面中**不要出现任何额外的手**（用户的鼠标小手光标就是摸头的手）。
> **自动兼容**：将抠好图的 `pet.webp` 放入 `assets/skins/<skin_id>/` 后，程序会自动识别并在摸头时无缝切换为该视频（同时叠加鼠标跟随微歪头、小手光标与爱心粒子）；没有 `pet.webp` 的皮肤会自动使用纯程序 Q 弹形变 + 腮红 + 爱心效果。

#### 中文提示词
```text
固定三脚架正面平视机位，镜头完全静止，无任何推拉、缩放或晃动。纯色摄影棚背景、柔和均匀光照、人物服装、头饰以及桌面上的白色键盘和右侧白色鼠标位置全程绝对静止。
动作描述：从首帧姿势自然衔接，双手始终乖巧轻搭在键盘左右两侧边缘不动。人物像是被温柔抚摸头顶一般，双眼幸福地弯成弯弯的月牙眯眯眼微笑，嘴角甜甜上扬，脸颊微微泛红；脑袋带着享受和撒娇的感觉极轻微地微微上蹭并轻柔左右微晃，肩膀放松，神态治愈乖巧。
严格约束：画面中严禁出现任何人的手或额外物体去摸头（仅表现人物被摸头后的开心享受表情与轻微头部晃动）；双手不离开键盘两侧；键盘与鼠标全程固定不动；背景纯色无变化，无爱心贴纸、无文字、无水印。
```

#### English Prompt
```text
Locked static tripod camera, straight-on eye-level medium close-up, zero camera movement, no zoom, no pan. Keep the uniform studio background, soft even lighting, outfit, hat, and the stationary white keyboard and white mouse on the desk completely unchanged.
Motion: Starting seamlessly from the first frame, both hands stay calmly resting on the left and right edges of the keyboard without lifting. As if being gently patted on the head, the character closes their eyes into a happy crescent-eyed smile with a sweet beaming expression and a subtle rosy blush on the cheeks, gently nuzzling their head slightly upward and swaying softly side to side in cozy contentment.
Strict constraints: Do NOT show any hand, fingers, or extra object touching the character's head—only show the character's happy head-pat reaction and subtle head sway. Keep both hands resting on the keyboard edges, and keep the keyboard and mouse completely fixed. Clean static studio background, no cartoon hearts, no text, no watermark.
```

---

## 四、生成后接入项目的标准流程

1. **按皮肤英文 ID 归档原始视频**：
   ```text
   raw_videos/<skin_id>/
   ├── idle.mp4
   ├── typing.mp4
   ├── mouse.mp4
   └── slam.mp4
   ```
2. **使用 BiRefNet 精修抠图脚本生成透明 WebP 皮肤**：
   在 [scripts/rebuild_skins_birefnet.py](scripts/rebuild_skins_birefnet.py) 的 `SKIN_SPECS` 中登记新皮肤的裁剪帧段与键盘坐标，执行：
   ```powershell
   python scripts/rebuild_skins_birefnet.py --skins <skin_id> --workers 3 --threads 4
   ```
3. **自动识别与打包**：
   生成产物自动落盘到 `assets/skins/<skin_id>/`（含 `idle/typing/mouse/slam/poster.webp` 与 `meta.json`），桌宠主程序启动时会自动扫描加载，无需改业务逻辑；发布新版本前运行 `packaging/build.ps1` 验证打包即可。
