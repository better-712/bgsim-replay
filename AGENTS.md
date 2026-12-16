# 给 AI 助手的说明：把模型接进来对打，再看录像

这份文件写给帮用户干活的 AI（Claude Code、Codex、Cursor 等）。
目标：让用户自己的炉石酒馆战棋模型坐上座位对打，保存录像，在网页里从任意座位回看。

## 三步

1. 写一个类，有 `act(game, seat) -> int`。从 [examples/players/template.py](examples/players/template.py) 复制。
2. 用 [scripts/match.py](scripts/match.py) 打比赛，录像自动存进 `data/recordings/`。
3. 启动网页，首页点「录像观战」。

**不需要改** `engine/`、`src/` 里的任何文件。

## 1. 环境

- Python 3.10 以上、Rust 工具链、Node.js 20 以上。
- 规则引擎 `taverngym` 要单独安装。**用模型训练时用的那一份引擎**，版本不同，观测和动作可能对不上。用户没有的话：

```bash
git clone https://github.com/PrentendYan/taverngym-37.2
cd taverngym-37.2 && pip install .
```

- 网页：在本仓库根目录运行 `npm install && npm run build`。

检查引擎：

```bash
python -c "import taverngym as t; print(t.version(), t.game_version(), t.N_ACTIONS, t.OBS_FLOATS, t.OBS_CARDS)"
```

公开版输出的后三个数是 `245 3227 124`。如果和模型的输入、输出大小不同，先问用户模型是用哪个引擎练的，**不要靠补零或截断硬凑**。

## 2. 接口

```python
class Player:
    def __init__(self):                 # 不带参数；在这里加载一次模型
        ...
    def act(self, game, seat) -> int:   # 轮到 seat 行动时调用，返回一个合法动作
        ...
```

`game` 是 `taverngym.Game`，常用的有：

| 调用 | 内容 |
|---|---|
| `game.observe(seat)` | `(features, cards)` 两段 bytes：小端 float32 × `OBS_FLOATS`，小端 int32 × `OBS_CARDS` |
| `game.legal_mask(seat)` | bytes，长 `N_ACTIONS`，1 表示合法 |
| `game.view(seat)` | 这个座位能看到的局面，JSON 字符串；`view["actions"]` 是各类动作的起始编号 |
| `game.turn` | 当前回合 |
| `game.bot_action(seat)` | 引擎自带脚本电脑的选择 |
| `taverngym.layout()` | 观测向量各块的大小 |
| `taverngym.action_name(a)` / `taverngym.card_info(i)` | 动作名 / 卡牌说明 |

动作编号（公开版 245 个）：

| 编号 | 动作 |
|---|---|
| 0 / 1 / 2 / 3 | 结束回合 / 刷新 / 冻结 / 升本 |
| 4–5 | 英雄技能 |
| 6 / 7 | 黑暗之赐 / 取消选目标 |
| 8–15 | 买商店第 0–7 张 |
| 16–22 | 卖场上第 0–6 个 |
| 23–29 | 发动场上第 0–6 个 |
| 30–45 | 选择第 0–15 项（选英雄、发现、选目标等） |
| 46–125 | 手牌 h 打到位置 p：`46 + 8*h + p` |
| 126–195 | 手牌 h 磁力到随从 m：`126 + 7*h + m` |
| 196–244 | 随从 m 移到位置 p：`196 + 7*m + p` |

**注意**

- **选英雄也是模型的动作**，第一次调用时只有 30 以后的选项合法。
- 每次只返回一个动作，脚本会反复调用，直到模型自己选 0 结束回合。
- 一个座位一回合最多 200 个动作，超过后脚本替它结束回合。模型一直来回移动随从时会碰到。
- 一个 `Player` 实例负责它的所有座位。**有记忆的模型**（RNN、历史帧）要按 `seat` 分开保存状态，并在选英雄时（`game.turn == 0`）清空。
- 输入处理要和训练时**完全一样**：归一化、额外特征、历史、动作屏蔽。对不上时模型也能跑，只是会乱打。
- 抽样还是取最高分，要和用户说清楚。想让结果能重复，就固定随机种子。
- **不要把 `game.state_json()` 给模型看**，里面有对手和牌池的隐藏信息。`observe` 和 `view` 只含这个座位该知道的。

PyTorch 示例：

```python
import numpy as np, torch
from my_project.model import Net            # 用户自己的网络

class Player:
    def __init__(self):
        self.net = Net()
        self.net.load_state_dict(torch.load("model.pt", map_location="cpu", weights_only=True))
        self.net.eval()

    @torch.inference_mode()
    def act(self, game, seat):
        f, c = game.observe(seat)
        x = torch.from_numpy(np.frombuffer(f, "<f4").copy())[None]
        cards = torch.from_numpy(np.frombuffer(c, "<i4").copy()).long()[None]
        legal = torch.from_numpy(np.frombuffer(game.legal_mask(seat), np.uint8).copy()).bool()
        logits = self.net(x, cards)[0]
        return int(logits.masked_fill(~legal, -torch.inf).argmax())
```

## 3. 对打

```bash
# 4 个我的模型 对 4 个脚本电脑，打 8 局，存前 3 局录像
python scripts/match.py --player my_player.py:Player=mine --seats 4 --games 8

# 新旧模型各 4 个座位
python scripts/match.py --player new.py:Player=new --seats 4 --player old.py:Player=old --seats 4 --games 200 --save 5
```

- `=` 后面是录像和结果里显示的名字。**录像如果要公开，先确认名字能不能公开。**
- 没占的座位由脚本电脑补上。内置玩家还有 `random`，适合检查流程。
- 座位每局轮换一位，所以局数最好是 8 的倍数。
- 引擎设置要和训练时一致，用 `--config '{"键": 值}'`；全部字段见 `taverngym.default_config_json()`。
- 最后输出每个名字的平均名次、第一名率、前四率。八个座位一样强时，分别约为 4.5、12.5%、50%。
- **几局说明不了强弱**，比较两个模型至少打几百局，并把局数一起告诉用户。

## 4. 看录像

```bash
npm run build
python engine/server.py --port 8787      # 用装了 taverngym 的那个 Python
```

打开 http://127.0.0.1:8787 ，首页点「录像观战」。可以播放、单步、调速、切换座位、看战斗；不打开录像也能看 8 个座位的最终阵容。
录像在别的文件夹时，启动前设置环境变量 `BGSIM_RECORDINGS=文件夹`。

## 已有自己的对战程序

不用改成上面的写法，只要按发生的先后顺序记下每个 `[座位, 动作]`，写成：

```json
{"seed": 1, "config": {}, "steps": [[0, 30], [1, 31]], "players": {"0": "mine"},
 "meta": {"placements": [1, 2, 3, 4, 5, 6, 7, 8], "turns": 15, "races": ["DRAGON"], "note": ""}}
```

- `seed` 和 `config` 必须就是创建 `taverngym.Game` 时用的。`players` 和 `meta` 可以不写。
- 8 个座位的动作**都要记**，包括脚本电脑的，而且全局顺序不能乱：所有座位共用一个随机数序列。
- 只支持从 `Game(seed, config)` 开始的完整对局，中途载入的存档不行。

## 常见问题

| 现象 | 原因 |
|---|---|
| `chose illegal action` | 没用 `legal_mask` 屏蔽，或动作编号和引擎不一致 |
| 页面提示「引擎版本和录制时不同」 | 录制和观看用了不同的 taverngym，换回同一个 |
| 模型名次接近随机 | 先查输入处理、卡牌编号、引擎版本和设置是否和训练时一致 |
| 网页打开是空白 | 没运行 `npm run build` |
| 有些牌没有图 | 图片来自社区 CDN，没有的会显示问号，不影响对局 |

## 完成前检查

1. 用模型打 1 局，没有报错。
2. 打 8 局以上，对脚本电脑的名次合理。
3. 启动网页，确认录像能打开，播放到最后一步，名次和脚本输出一致。
4. 告诉用户：改了哪些文件、用的哪个引擎版本、打了多少局、结果如何。
