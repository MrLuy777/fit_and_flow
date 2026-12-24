import {
  BookOpen,
  CalendarDays,
  CheckSquare,
  ClipboardList,
  ScanLine,
  Sparkles,
  Utensils,
} from 'lucide-vue-next';
import type { Component } from 'vue';

export type ModuleId =
  | 'diet'
  | 'foods'
  | 'training'
  | 'stats'
  | 'exercises'
  | 'tasks'
  | 'ai_import';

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
    id: 'diet',
    path: '/diet',
    label: '饮食营养',
    shortLabel: '饮食',
    description: '三餐记录、热量与宏量营养素追踪',
    icon: Utensils,
    ready: true,
  },
  {
    id: 'foods',
    path: '/foods',
    label: '食品入库',
    shortLabel: '入库',
    description: '拍一下食物营养成分表，自动识别并存入个人食品库',
    icon: ScanLine,
    ready: true,
  },
  {
    id: 'training',
    path: '/training',
    label: '训练计划',
    shortLabel: '计划',
    description: '训练计划卡片管理、动作顺序与一键开练',
    icon: ClipboardList,
    ready: true,
  },
  {
    id: 'stats',
    path: '/stats',
    label: '训练统计',
    shortLabel: '统计',
    description: '按日历查看每月训练计划打卡记录与训练报告',
    icon: CalendarDays,
    ready: true,
  },
  {
    id: 'exercises',
    path: '/exercises',
    label: '动作库',
    shortLabel: '动作',
    description: '自定义动作、视频演示、历史容量与 PR',
    icon: BookOpen,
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
    id: 'ai_import',
    path: '/ai-import',
    label: 'AI动作库导入',
    shortLabel: 'AI导入',
    description: 'B站链接一键导入或离线视频上传，AI拆解动作并审核入库',
    icon: Sparkles,
    ready: true,
  },
];
