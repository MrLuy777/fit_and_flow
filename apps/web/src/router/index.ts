import { createRouter, createWebHistory } from 'vue-router';
import AiImportView from '../views/AiImportView.vue';
import DietView from '../views/DietView.vue';
import ExerciseDetailView from '../views/ExerciseDetailView.vue';
import ExercisesView from '../views/ExercisesView.vue';
import TasksView from '../views/TasksView.vue';
import TrainingPlanDetailView from '../views/TrainingPlanDetailView.vue';
import TrainingStatsView from '../views/TrainingStatsView.vue';
import TrainingView from '../views/TrainingView.vue';
import WorkoutRunView from '../views/WorkoutRunView.vue';

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/training' },
    { path: '/training', name: 'training', component: TrainingView },
    { path: '/training/new', name: 'training-plan-new', component: TrainingPlanDetailView },
    { path: '/training/:id', name: 'training-plan-detail', component: TrainingPlanDetailView },
    { path: '/workout', name: 'workout-run', component: WorkoutRunView },
    { path: '/stats', name: 'training-stats', component: TrainingStatsView },
    { path: '/tasks', name: 'tasks', component: TasksView },
    { path: '/exercises', name: 'exercises', component: ExercisesView },
    { path: '/exercises/:id', name: 'exercise-detail', component: ExerciseDetailView },
    { path: '/fitness', redirect: '/training' },
    { path: '/diet', name: 'diet', component: DietView },
    { path: '/ai-import', name: 'ai-import', component: AiImportView },
    { path: '/:pathMatch(.*)*', redirect: '/training' },
  ],
});
