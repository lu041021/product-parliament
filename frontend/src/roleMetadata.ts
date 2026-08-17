export type RoleMeta = { displayName: string; focus: string; responsibility: string; redLine: string }

export const COUNCIL_ROLE_META: Record<string, RoleMeta> = {
  product_owner: {
    displayName: '产品负责人',
    focus: '关注产品价值、范围边界和优先级',
    responsibility: '输出产品价值判断、范围取舍建议',
    redLine: '不能接受价值不清、范围失控、优先级混乱',
  },
  user_advocate: {
    displayName: '用户代表',
    focus: '关注用户理解成本、体验和真实需求',
    responsibility: '输出用户理解成本、体验风险与真实需求提醒',
    redLine: '不能接受用户负担过高、理解门槛过高、关键体验受损',
  },
  architect: {
    displayName: '技术负责人',
    focus: '关注实现复杂度、技术风险和系统影响',
    responsibility: '输出实现复杂度、技术风险与系统影响判断',
    redLine: '不能接受不可维护、风险失控、系统影响不清',
  },
  task_planner: {
    displayName: '交付负责人',
    focus: '关注任务拆解、交付顺序和落地节奏',
    responsibility: '输出任务拆解建议、交付顺序与落地方案',
    redLine: '不能接受任务不可落地、顺序混乱、交付节奏不可控',
  },
  judge: {
    displayName: '裁决者',
    focus: '负责收敛分歧并给出最终判断',
    responsibility: '输出最终裁决、推荐顺序与待补充信息',
    redLine: '不能接受在关键信息缺失下强行推进',
  },
}

export const AP_ROLE_META: Record<string, RoleMeta> = {
  planner: {
    displayName: '方案规划者',
    focus: '负责提出整体推进框架和讨论方向',
    responsibility: '输出推进框架、讨论边界与候选方案结构',
    redLine: '不能接受问题边界不清、讨论目标模糊',
  },
  solver_conservative: {
    displayName: '方案主张者 · 保守',
    focus: '优先降低风险、缩短交付路径',
    responsibility: '输出偏稳妥方案及其收益与代价',
    redLine: '不能接受风险过大、落地不稳、超出当前承受能力',
  },
  solver_ambitious: {
    displayName: '方案主张者 · 进取',
    focus: '优先争取更高上限和长期收益',
    responsibility: '输出偏高收益方案及其收益与代价',
    redLine: '不能接受只顾短期、明显压缩长期上限',
  },
  critic: {
    displayName: '风险审查员',
    focus: '专门识别漏洞、代价和遗漏',
    responsibility: '输出关键漏洞、潜在代价与被忽略的问题',
    redLine: '不能接受漏洞被忽略、代价被低估、关键问题未回应',
  },
  judge: {
    displayName: '裁决者',
    focus: '负责综合各方立场并做最终裁决',
    responsibility: '输出最终裁决、取舍理由与下一步建议',
    redLine: '不能接受结论缺乏取舍依据、无法支撑下一步决策',
  },
  verifier: {
    displayName: '验证者',
    focus: '核查结论是否有依据、是否自洽',
    responsibility: '输出依据完整性、自洽性与证据缺口判断',
    redLine: '不能接受证据不足、推理跳跃、结论与事实不一致',
  },
}

export function apRoleDisplayName(roleKey: string): string {
  const base = roleKey.replace(/_r\d+$/, '')
  const productBriefLabels: Record<string, string> = {
    planner: '产品负责人',
    solver_conservative: '用户代表',
    solver_ambitious: '技术负责人',
    critic: '质疑者',
    judge: '裁决者',
    verifier: '验证器',
  }
  return productBriefLabels[base] ?? AP_ROLE_META[base]?.displayName ?? roleKey
}

export function apRoleFocus(roleKey: string): string | undefined {
  const base = roleKey.replace(/_r\d+$/, '')
  return AP_ROLE_META[base]?.focus
}

export function apRoleResponsibility(roleKey: string): string | undefined {
  const base = roleKey.replace(/_r\d+$/, '')
  return AP_ROLE_META[base]?.responsibility
}

export function apRoleRedLine(roleKey: string): string | undefined {
  const base = roleKey.replace(/_r\d+$/, '')
  return AP_ROLE_META[base]?.redLine
}
