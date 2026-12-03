/**
 * Lightweight system notes page (no config center yet).
 */

<template>
  <div class="ts-page">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">系统说明</h2>
        <p class="ts-page-subtitle">当前能力边界与文档入口</p>
      </div>
    </div>

    <el-card shadow="never">
      <h3>技术栈</h3>
      <p>Vue 3 + FastAPI + PostgreSQL；Schema 仅通过 Alembic 演进。</p>

      <h3>角色说明</h3>
      <p>
        普通管理员对应教学侧（题库 / 组卷 / 考试 / 阅卷）；主管部门管理员额外负责注册审核、部门与反馈工单。
        暂未拆独立「教师」角色。
      </p>

      <h3>考试生命周期</h3>
      <ul>
        <li>草稿 → 发布（固化试卷快照）→ 运行态（未开始 / 进行中 / 已结束）→ 归档</li>
        <li>成绩需单独「公布」后学生才可见分数与解析；取消考试请移入回收站</li>
      </ul>

      <h3>文档</h3>
      <ul>
        <li>全功能与管理结构：docs/系统功能与管理结构总览.md</li>
        <li>验收与缺口：docs/implement/第一次优化实施结果.md</li>
        <li>本轮增强：docs/implement/features/考试生命周期增强实施记录.md</li>
      </ul>

      <h3>尚未建设 / 部分能力</h3>
      <p>聊天推送与群聊增强、操作审计表、系统参数中心、补考流程、独立课程模块、试卷与考试拆实体。</p>
      <p class="muted">文档索引：docs/README.md</p>
    </el-card>
  </div>
</template>

<style scoped lang="scss">
h3 {
  margin: 1.2em 0 0.4em;
  font-size: 15px;
}

p,
li {
  margin: 0.35em 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--ts-text-secondary);
}

ul {
  padding-left: 1.2em;
}
</style>
