# 参赛推进清单

2026-12-24 更新。选题为中西部与华南区域赛 OS 功能挑战赛道 `proj5`「课程实践案例」，方向为用户级线程调度与 I/O 等待。作品从本校的用户级线程与 I/O 多路复用实验延伸，课程来源见 [来源与自主实现记录](PROVENANCE.md)。

已完成 openEuler 虚拟机复核与离线回放，详见[报告](COMPETITION_REPORT.md)。下文保留筹备清单，提交状态以平台归档为准。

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

作品评审可从[报告](COMPETITION_REPORT.md)、[AI 使用记录](../AI_USAGE.md)、[演示讲稿](DEMO.md)和[教师指南](TEACHING.md)开始。历史 socket 与运行时测量见 [实验说明](SERVICE_VALIDATION.md) 和 [优化记录](OPTIMIZATION.md)，引用时注明对应版本与负载。

## 交付复核

| 技术方案 2.2 参考权重 | 核对办法 |
|---|---|
| 执行展示 30% | 解压参赛 ZIP，执行验收脚本，重算九组结果，定位同一对任务的交接 |
| 文档 20% | 读报告里的机制、负载、早晚到对照、历史性能和限制 |
| 工程规范 20% | 核对代码注释、失败归档、故障注入测试、源码清单及许可 |
| AI 工具说明 10% | 对照分期记录、提交历史和个人调试依据，个人工作仅按事实认定 |
| 视频 20% | 检查演示能否播放、说明是否与原始数据一致，按 3.1.2 将百度网盘分享链接放入 README |

发布到 GitHub 后仍需核对赛事仓库的公开可见性、master 分支、平台归档提交和视频分享权限。自动归档若显示零次提交，不能据此确认交付。个人证件和报名材料不得加入公开仓库。
