import {
  BookOpen,
  CheckSquare,
  Dumbbell,
  LayoutDashboard,
  Utensils,
} from 'lucide-vue-next';
import type { Component } from 'vue';

export type ModuleId = 'dashboard' | 'tasks' | 'training' | 'exercises' | 'diet';

export interface AppModule {
  id: ModuleId;
  path: string;
  label: string;
  shortLabel: string;
  description: string;
  icon: Component;
  ready: boolean;
}

export const APP_MODULES: AppModule[] = [
  {
    id: 'dashboard',
    path: '/',
    label: '总览',
    shortLabel: '总览',
    description: '今日概览、服务状态与局域网入口',
    icon: LayoutDashboard,
    ready: true,
  },
  {
    id: 'tasks',
    path: '/tasks',
    label: '日常事项',
    shortLabel: '事项',
    description: '待办清单、习惯打卡与分类管理',
    icon: CheckSquare,
    ready: true,
  },
  {
    id: 'training',
    path: '/training',
    label: '训练计划',
    shortLabel: '训练',
    description: '训练模板、组数/重量记录与 PR 追踪',
    icon: Dumbbell,
    ready: true,
  },
  {
    id: 'exercises',
    path: '/exercises',
    label: '动作库',
    shortLabel: '动作',
    description: '肌群分类、动作要点与个人 PR 档案',
    icon: BookOpen,
    ready: true,
  },
  {
    id: 'diet',
    path: '/diet',
    label: '饮食营养',
    shortLabel: '饮食',
    description: '三餐记录、热量与宏量营养素追踪',
    icon: Utensils,
    ready: false,
  },
];
