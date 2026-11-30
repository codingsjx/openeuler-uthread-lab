# 参赛推进清单

更新于 2026-11-29。拟报中西部与华南区域赛 OS 功能挑战赛道 `proj5`「课程实践案例」，方向为用户级线程调度与 I/O 等待。作品从本校的用户级线程与 I/O 多路复用实验延伸，课程来源见 [来源与自主实现记录](PROVENANCE.md)。

## 报名与时间

队长需核对平台报名状态、队员名单与指导教师。章程列出的报名截止日为 **2026-12-27**，作品须在该日期前按赛题要求将源代码和设计实现文档提交至指定托管平台。队伍 1～3 人，至少一位且最多两位指导教师。报名证明由本人通过官方平台提交。

依据：[区域赛章程](https://course.educg.net/pages/contest/contest.jsp?contestCID=0&contestID=z0ZUSt-KKQQ&doVisit=true&my=false)、[功能挑战入口](https://course.educg.net/sv2/indexexp/contest/contest.jsp?contestCID=0&contestID=gR2x_AABPV0&doVisit=true&my=false)、[赛题列表](https://os.educg.net/#/sList?TYPE=26OS_ZXHNF)。平台部分阶段带旧年份标签，以当届章程、赛题正文及通知为准。

## 赛题评审项与作品证据

| 评审项 | 现有证据 | 提交前验收 |
| --- | --- | --- |
| 功能完成度 | 运行时、请求服务及功能回归，基线提交 `962e714` 已通过 [Ubuntu 与 openEuler CI](https://github.com/codingsjx/openeuler-uthread-lab/actions/runs/44011851991) | 最终提交版在干净 openEuler 环境完成 `make check-linux`，保留版本、环境和输出 |
| 特色与创新性 | 基于事件轨迹的用户级调度与容量交接对照实验。固定资源预算和慢客户端发送计划，比较阶段感知策略与两档固定期限基线 | 运行 `make admission-demo`，用轨迹核对等待、取消与容量交接的顺序，用客户端实际响应说明取舍 |
| 教学实践价值 | [学生实验指南](ADMISSION_DEMO.md)含预测、运行、取证和解释任务 | 请一位未参与实现的同学独立完成，记录实际用时、遇到的障碍与需要的提示 |
| 文档规范 | 已有[参赛设计与证据说明](COMPETITION_REPORT.md)、[实现说明](DESIGN.md)、[课程衔接](COURSE_STATUS.md)与[来源记录](PROVENANCE.md) | 按四项评审重点组织设计实现报告，核对源码版本、实验来源、局限、队员贡献和 AI 使用说明 |

报告先交代课程问题与运行时实现，再用满载对照解释三种策略的分歧和任务交接。补充合法慢请求在两种到达顺序下的结果，最后给出学生复现记录。历史 socket 与运行时测量见 [实验说明](SERVICE_VALIDATION.md) 和 [优化记录](OPTIMIZATION.md)，引用时注明对应版本与负载。

## 队内建议安排

以下日期为建议，不是官方新增期限。

| 时间 | 产出与建议分工 |
| --- | --- |
| 12 月上旬 | 确认报名与选题，完成干净环境验证和学生独立复现 |
| 12 月中旬 | 完成正式报告、演示与模拟答辩，冻结提交版本 |
| 12 月 27 日前 | 按平台要求提交源码和设计实现文档，核对上传结果 |
