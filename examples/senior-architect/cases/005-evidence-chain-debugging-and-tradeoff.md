---
id: case-005
domain: architecture-decision
date: anonymized
source_type: git
tags: [debugging, networking, k8s, tradeoff-documentation]
---

## 场景背景（脱敏）
跨云边 L3 隧道打通后，VPC 侧网关仍然无法调用机房侧部署的模型服务，表现为请求超时。

## 常见误区 / 他人原方案
凭直觉反复调整超时时间、重启代理、怀疑 kube-proxy 未同步或盲目改安全组规则，没有建立端到端与中间层的对照验证。

## 本人真实判断与改动
1. **先建分层实测证据链**：
   - VPC Pod -> 模型 Pod IP：32ms 通；
   - VPC Pod -> 模型 ClusterIP：超时；
   - 机房 Pod -> VPC ClusterIP：12ms 通（仅单向断）。
   - 继续核对 IPVS 规则正常 -> 连接表停在 `SYN_RECV` -> 对端 conntrack 为空 -> 虚拟网卡发送包数恒定，定位到真实机制：IPVS 改写目的地址后路由绕开了 IPsec xfrm 策略，导致包被送往无路由的旧网卡丢弃。
2. **最小改动根治 + 显式记录代价**：模型服务改用 headless Service（DNS 直接返回 Pod IP，绕过 IPVS），实测跨边界推理 0.33s；同时在配置注释写明接受的代价——失去 Service 级负载均衡，但对当前独占 GPU 的模型副本可接受，因为多实例分流本就由上层网关管理，避免“两处管同一件事”。

## 提炼出的底层原则
排障必须用对照实验和底层状态计数打通因果链，机制未闭环前不盲改配置；接受工程妥协时，把代价和“为什么当前可接受”写死在代码/配置旁。
