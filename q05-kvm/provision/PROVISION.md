# 用 KVM 把邮件 daemon 装到被控端

> **外部/计划**：本仓库**不含** `mailbridge/` 源码，本文件是外部项目的部署单。
> 状态：🔧 外部/计划；通道定位见 [通道·邮件](../../docs/guide/channels.md#mail)。
> 文中的外部程序命令以 `mailbridge/` 项目为准，不保证在本仓库根目录可直接执行。

> 结论：**能，而且不需要碰那台 Windows。**
> 被控端已有 Java，所以只需要搬 **850KB**，而 Q0.5 的 USB-A 口正好是一条现成的摆渡通道。

---

## 1. 为什么这件事突然变简单了

| | 之前 | 现在 |
|---|---|---|
| JRE | 要搬 ~40MB，几乎不可能 | **已有，不用搬** |
| jar | 826KB | 826KB（还是这个） |
| 配置文件 | 要在 Windows 上敲密码 | **在 Mac 上生成，一起摆渡** |
| 总搬运量 | 40MB+ | **850KB** |

850KB 这个量级，U 盘一秒钟就过去了。真正的门变成了"**怎么让 U 盘出现在 Windows 那边**"。

## 2. 关键：Q0.5 的 USB-A 口就是摆渡口

Q0.5 侧面那个 USB-A，接的是一颗 USB 切换芯片——它可以在**上位机**和**被控端**之间路由。

```
        ┌────────────── Q0.5 ──────────────┐
        │                                   │
Mac ◄───┤ Type-C（键鼠+视频，不受影响）      │
        │                                   │
        │   USB-A ◄──[切换芯片]──┐          │
        └───────────────────────┼──────────┘
                                │
                    ┌───────────┴───────────┐
                 Mac 侧                 Windows 侧
```

于是 U 盘变成了一个**双向信箱**：

```bash
# 1. 让盘出现在 Mac 上，把东西拷进去
python -m q05kvm.cli usb-master
cp provision/bundle/* /Volumes/STICK/

# 2. 让盘出现在 Windows 上，那边就能读到
python -m q05kvm.cli usb-target
```

**全程不需要起身。** 这条通道补上了 KVM 原本最大的短板——它传不了文件。

> ⚠️ 这条依赖固件里的 `0x6F` 切换命令（开源固件 ElluIFX HIDpatch 已实现，`usb_switch()` 已封装），
> 但**硬件行为未实测**。第一次用先 `usb-status` 看一眼返回的路由状态对不对。

## 3. 三条搬运路线

| 路线 | 前提 | 要碰机器吗 | 推荐度 |
|---|---|---|---|
| **USB 摆渡** | U 盘不被策略拦 | 否 | ⭐⭐⭐ |
| 网络下载 | 目标机能出网 | 否 | ⭐⭐ |
| **纯键盘敲** | 目标物 ≤ 15KB | 否 | ⭐⭐ 见第 3.1 节 |

### 3.1 纯键盘的真实代价

每个字符 = 按下 + 松开 = 两次 USB 中断传输，再加每行一次 OCR 校验。
实测模型大约 **45～90 字符/秒**：

| 要传的东西 | 编码后 | 预计耗时 | 判定 |
|---|---|---|---|
| `mailbridge.jar` 850KB | 113 万字符 | **5.8 小时** | ❌ |
| 单文件 Java 源码 15KB | 2 万字符 | **6.2 分钟** | ✅ |

```bash
./agent/.venv/bin/python -m q05kvm.kbdferry mailbridge.jar    # 自己估一下
```

**结论：键盘只能传 KB 级。**所以真正该做的是**把要传的东西做小**（见第 9 节）。

传输格式（`kbdferry` 生成，已验证可往返）：

```
echo <base64片段> >> C:\mb\payload.b64     ← 每行 200 字符，可断点续传
...
certutil -decode payload.b64 payload.bin     ← Windows 自带，不用装任何东西
```

不做"直接敲源码"——cmd 的 `echo` 会把 `& | < > % ^` 吃掉，
Java 源码里泛型和逻辑运算符全中招。base64 只有字母数字和 `+/=`，才是安全的。

网络下载那条其实只要一行：

```
curl -o C:\mb\mailbridge.jar http://<你的服务器>/mailbridge.jar
```

如果目标机能出网，这条路最省事——但受管控机器通常出网受限，且下载可执行文件会被拦。
**先试 USB 摆渡，那条最不依赖策略。**

## 4. 完整流程

### 在 Mac 上（5 分钟）

```bash
# 1. 生成摆渡包（会自动生成 secret 并写回 mac/config.json）
cd q05-kvm/provision
python3 stage.py \
    --mac-config ../../mailbridge/mac/config.json \
    --out ./bundle --drive E: --target 'C:\mb'

# 2. U 盘插到 Q0.5 的 USB-A 口，切到 Mac
cd ../agent
./.venv/bin/python -m q05kvm.cli usb-master
cp ../provision/bundle/* /Volumes/<你的U盘>/

# 3. 切到被控端
./.venv/bin/python -m q05kvm.cli usb-target
```

### 在 KVM 终端上（照着 `TYPE-THIS.txt` 敲）

```
mkdir C:\mb
copy E:\mailbridge.jar C:\mb\
copy E:\config.properties C:\mb\
cd /d C:\mb
java -jar mailbridge.jar selftest
start /b java -jar mailbridge.jar config.properties
```

**第 5 条是关键验证点**：输出最后一行必须是

```
24 通过, 0 失败
```

看到了才往下走。看不到说明 Java 版本不对，先解决那个。

### 验证

```bash
# Mac 上发一封
cd mailbridge/mac
./mailsend.py --wait "echo boot-ok"
```

收到回信就说明整条链通了。之后 KVM 就可以退居备用。

## 5. 为什么配置也在 Mac 上生成

如果按最初的思路——在 Windows 上敲 `init --imap-pass 授权码`——那么：
- 授权码会出现在屏幕上
- 会被 OCR 读进帧日志
- 会留在 `shots/` 的截图里

**密码不该出现在任何会被记录的地方。** 所以 `stage.py` 在 Mac 侧就把
`config.properties` 生成好，跟 jar 一起摆渡。屏幕上永远只有文件名。

代价是 `TYPE-THIS.txt` 里不能有任何密钥——这一条有测试保证（见下）。

## 6. 收尾（别忘）

1. **把 `config.properties` 从 U 盘删掉**——里面有授权码
2. `usb-master` 把盘切回来（路由命令只有 `usb-master` / `usb-target` / `usb-status`）
3. Windows 侧确认 daemon 在跑：`tasklist | findstr java`

## 7. 装完之后的分工

```
        ┌──── 稳态 ────┐
Mac ────┤  邮件通道    ├──── Windows（跑任务，20s 轮询）
        └──────────────┘
               │ 邮件断了 / 被拦 / 要进 BIOS
               ▼
        ┌──── 兜底 ────┐
Mac ────┤  KVM 通道    ├──── Windows（敲命令、看蓝屏、改 BIOS）
        └──────────────┘
```

KVM 从"主力"变成"引导器 + 保险丝"。这正是两条通路最合理的关系：
**平时用邮件（精确、能传文件），出事用 KVM（零安装、能进 BIOS）。**

## 8. 如果 USB 被策略拦了

症状：`usb-target` 之后 Windows 那边看不到盘。

按这个顺序试：

1. **`usb-status`**：确认 direction 字段真的切过去了
2. **网络下载**：`curl` 一行，前提是能出网
3. **退到纯键盘**：这条路对 850KB 不现实，但可以反过来——
   用 KVM 把 `init` 敲出来（配置短、只有几百字符），jar 用别的方式送
4. **如果都不行**：那这台机器只能走 KVM-only，邮件方案作废

## 9. 已经做完了：零依赖单文件版

被控端是开发机、有 JDK，于是可以走 **JDK 11+ 的单文件源码启动**：

```
java MailBridge.java config.properties
```

不用 javac、不用 jar、不用 Maven，整个交付物就是**一个 17.8KB 的 .java 文件**。
`java.base` 里就有 socket、TLS、HMAC，所以零第三方依赖。

| | 完整版 jar | 零依赖单文件 |
|---|---|---|
| 体积 | 850 KB | **17.8 KB** |
| 部署 | USB 摆渡 | **键盘 7.4 分钟** |
| 依赖 | angus-mail | 无 |
| 依赖 U 盘策略 | 是 | 否 |
| 依赖网络 | 是 | 否 |

```bash
# 自己算一下代价
./agent/.venv/bin/python -m q05kvm.kbdferry ../../mailbridge-lite/MailBridge.java
```

### 与完整版的唯一协议差异：正文 base64

零依赖版不实现 MIME 解析器（那要几百行，也就几百个 bug）。
所以约定：**正文一律 base64**，它只做一次解码。

`mac/mailsend.py` 已经改成发 base64 正文——完整版（jakarta.mail）会自动解码，
所以同一个发送端两种 daemon 都兼容。

### 验证到什么程度

`mailbridge-lite/test/e2e.py` 会真的起 JVM、真的开 socket、真的跑 IMAP 和 SMTP：

| 场景 | 结果 |
|---|---|
| 合法指令 → 执行 → 回信 | ✅ 主题 `RE t1 OK`，正文含退出码与输出 |
| 签名错误 | ✅ 不回信（不是报错，是彻底忽略） |
| 白名单外命令 | ✅ 回 `ERR`，不执行 |
| 重复 id | ✅ 只执行一次 |

10 项全过。**未验证的只剩 Windows 上那一跑**（路径分隔符、控制台编码这类差异）。

### 一个只有真跑才会发现的坑

IMAP 的 `FETCH` 响应里，正文是 `{字节数}` 字面量。如果图省事用 `BufferedReader` 读行，
它会把字面量后面的字节**提前吞进自己的缓冲区**，你再按字节数去读 `InputStream`，
位置已经错了——表现是正文乱码或截断，而且时好时坏。

必须放弃 `BufferedReader`，自己在同一个 `InputStream` 上做"读到 CRLF 为止"的行读取。
这个 bug 是在写测试的时候才被逼出来的。
