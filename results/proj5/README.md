# openEuler 实测证据 · 2026 年 12 月 24 日

两次采集均在 x86_64 QEMU 虚拟机的 openEuler 24.03 LTS SP3 上进行，每次解压至新目录。运行脚本由 Codex 调用，未计入学生独立复现。两项 make 命令均返回 0，九对 CSV 和 JSON 均通过检查。

|用途|下载|读结束前打点次数（阻塞 / 事件）|等待、取消、关闭、退出、接管行号|取消至接管（微秒）|
|---|---|---|---|---:|
|课堂取样|[oe-1224.tar.gz](oe-1224.tar.gz)|0 / 40|20、36、43、44、47|790|
|发布验收|[oe-final.tar.gz](oe-final.tar.gz)|0 / 40|20、36、43、44、47|1102|

第一份归档用于视频与离线回放，对应较早的教学包。第二份归档对应[提交 48827af 的源码包](https://github.com/codingsjx/openeuler-uthread-lab/blob/48827af427196f9d3bbc7a5c1b7b18ed34b0d6de/competition/openeuler-competition-acceptance.zip)。两次采集之间补充了教学内容、恢复调度检查与归档复核。不同运行的时间差混合了调度和系统负载等因素，不能用来认定优化幅度。

12 月 25 日补充了百度网盘演示链接和视频定位时间。[当前源码包](../../competition/openeuler-competition-acceptance.zip)与第二份实测归档的源码清单只在根目录 README.md 一项上不同。实验代码、测试、样本和验收脚本均未改变。

在完整仓库的根目录运行以下命令。前两条重新计算证据判定，并在临时目录用损坏的副本验证错误处理。第三条仅适用于保留 .git 的检出目录。

```sh
python3 tests/test_competition_evidence.py results/proj5/oe-1224.tar.gz
python3 tests/test_competition_evidence.py results/proj5/oe-final.tar.gz
python3 scripts/package_competition.py --check
```

要获取自己的样本，请在另一个空目录解压源码 ZIP 后运行 `bash acceptance/run-openeuler.sh`。轨迹中的 connection_closed 仅是程序标记。交接审计检查事件顺序，不独立证明内核关闭操作成功。

## 文件 SHA-256

```text
78723ee51d55ac5f98f83c2e5a77b65eb3a83e58a7fd624dad9c2c5a79c8289b  results/proj5/oe-1224.tar.gz
a2e6b92416a9eb3428d62ba3b1715a82d55926abcceed0f07f0851e7d94b910f  results/proj5/oe-final.tar.gz
f33522eb2f68bb173bc13e7b767ef5f9cc132e90f9802ba12cf094a8ae444b2a  competition/openeuler-competition-acceptance.zip
96dbfe8bbee3af9e94ed598687b7e3b6d2bf4be4956f9f019a4a7d1aeb4bc797  competition/demo.mp4
```
