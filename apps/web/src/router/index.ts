import { createRouter, createWebHistory } from 'vue-router';
import AiImportView from '../views/AiImportView.vue';
import DietLogView from '../views/DietLogView.vue';
import DietView from '../views/DietView.vue';
import ExerciseDetailView from '../views/ExerciseDetailView.vue';
import ExercisesView from '../views/ExercisesView.vue';
import FoodsView from '../views/FoodsView.vue';
import TasksView from '../views/TasksView.vue';
import TrainingPlanDetailView from '../views/TrainingPlanDetailView.vue';
import TrainingStatsView from '../views/TrainingStatsView.vue';
import TrainingView from '../views/TrainingView.vue';
import WorkoutRunView from '../views/WorkoutRunView.vue';

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/diet' },
    { path: '/diet', name: 'diet', component: DietView },
    { path: '/diet/log', name: 'diet-log', component: DietLogView },
    { path: '/foods', name: 'foods', component: FoodsView },
    { path: '/training', name: 'training', component: TrainingView },
    { path: '/training/new', name: 'training-plan-new', component: TrainingPlanDetailView },
    { path: '/training/:id', name: 'training-plan-detail', component: TrainingPlanDetailView },
    { path: '/workout', name: 'workout-run', component: WorkoutRunView },
    { path: '/stats', name: 'training-stats', component: TrainingStatsView },
    { path: '/tasks', name: 'tasks', component: TasksView },
    { path: '/exercises', name: 'exercises', component: ExercisesView },
    { path: '/exercises/:id', name: 'exercise-detail', component: ExerciseDetailView },
    { path: '/fitness', redirect: '/training' },
    { path: '/ai-import', name: 'ai-import', component: AiImportView },
    { path: '/:pathMatch(.*)*', redirect: '/diet' },
  ],
});
