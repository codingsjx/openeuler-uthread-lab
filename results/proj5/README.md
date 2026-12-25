# openEuler 实测证据 · 2026 年 12 月 24–25 日

三次基础验收均在 x86_64 QEMU 虚拟机的 openEuler 24.03 LTS SP3 上进行，每次解压至新目录。运行脚本由 Codex 调用，未计入学生独立复现。两项 make 命令均返回 0，九对 CSV 和 JSON 均通过检查。

|用途|下载|读结束前打点次数（阻塞 / 事件）|等待、取消、关闭、退出、接管行号|取消至接管（微秒）|
|---|---|---|---|---:|
|课堂取样|[oe-1224.tar.gz](oe-1224.tar.gz)|0 / 40|20、36、43、44、47|790|
|12 月 24 日验收|[oe-final.tar.gz](oe-final.tar.gz)|0 / 40|20、36、43、44、47|1102|
|12 月 25 日验收|[oe-1225.tar.gz](oe-1225.tar.gz)|0 / 40|20、39、46、47、50|1405|

第一份归档用于视频与离线回放，对应较早的教学包。第二份归档对应[提交 48827af 的源码包](https://github.com/codingsjx/openeuler-uthread-lab/blob/48827af427196f9d3bbc7a5c1b7b18ed34b0d6de/competition/openeuler-competition-acceptance.zip)。两次采集之间补充了教学内容、恢复调度检查与归档复核。不同运行的时间差混合了调度和系统负载等因素，不能用来认定优化幅度。

第三份归档是加入双向调度检查、离线时序回放和扩展实验工具后重新运行的结果。已核对归档中的 source-manifest.sha256 与[当前教学包](../../competition/openeuler-competition-acceptance.zip)完全相同。原演示视频仍使用第一份样本。

## 150 次时序实验

[下载原始归档](sweep-1225.tar.gz)。每个 trial 对应一份服务端轨迹和一份含客户端观测值、服务配置及退出计数的 JSON。单独的 trials.csv 汇总了所有运行。sources.sha256 记录采集使用的运行时、构建文件、同步测试与实验驱动，均与当前教学包中的同名文件一致。计划时刻是实验条件，不用于断言一定发生的事件。

|新端计划时刻|新端尝试减旧端补发（毫秒）|实际新端先尝试|
|---|---:|---:|
|340 ms|−11.516 至 −8.846|30 / 30|
|350 ms|−2.301 至 +1.810|18 / 30|
|360 ms|+7.931 至 +13.710|0 / 30|

在同为 350 ms 的计划下，实际发起连接与补发的先后并不固定。新端先尝试不一定代表服务端先处理新连接。区分两个时钟起点，见[第 5、29、36 次逐行分析](../../docs/REVIEW.md)。

## 在完整仓库复核

```sh
python3 tests/test_competition_evidence.py results/proj5/oe-1225.tar.gz
python3 tests/test_timing_evidence.py
python3 scripts/package_competition.py --check
```

前两项检查可离线进行。第一条在原始时序包存在时也会调用第二项。第三条需要带 .git 的检出目录。若要独立核验时序数据和源码，可在仓库根目录执行以下命令。

```sh
study=$(mktemp -d)
tar -xzf results/proj5/sweep-1225.tar.gz -C "$study" --strip-components=1
sha256sum -c "$study/sources.sha256"
python3 scripts/admission_sweep.py --verify "$study"
python3 scripts/timing_data.py "$study" --check
```

要获取自己的样本，请在另一个空目录解压源码 ZIP 后运行 `bash acceptance/run-openeuler.sh`。轨迹中的 connection_closed 仅是程序标记。交接审计检查事件顺序，不独立证明内核关闭操作成功。

## 文件 SHA-256


```text
78723ee51d55ac5f98f83c2e5a77b65eb3a83e58a7fd624dad9c2c5a79c8289b  results/proj5/oe-1224.tar.gz
a2e6b92416a9eb3428d62ba3b1715a82d55926abcceed0f07f0851e7d94b910f  results/proj5/oe-final.tar.gz
7ba14744862561a53e4b666062a9e4d3a33a4f46d1cb120f3f4f6045f5e022a8  results/proj5/oe-1225.tar.gz
4d8433a3448b739aaa27042e3091ac47777a75f7a4f5953a61abd5450e7da7e3  results/proj5/sweep-1225.tar.gz
277cb9d2a46a044fec14c48fa0bfa28ce992d99ea40f68e8be9e0afdd5985693  competition/openeuler-competition-acceptance.zip
96dbfe8bbee3af9e94ed598687b7e3b6d2bf4be4956f9f019a4a7d1aeb4bc797  competition/demo.mp4
```
