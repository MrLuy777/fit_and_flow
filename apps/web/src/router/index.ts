import { createRouter, createWebHistory } from 'vue-router';
import DashboardView from '../views/DashboardView.vue';
import DietView from '../views/DietView.vue';
import ExercisesView from '../views/ExercisesView.vue';
import TasksView from '../views/TasksView.vue';
import TrainingView from '../views/TrainingView.vue';

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'dashboard', component: DashboardView },
    { path: '/tasks', name: 'tasks', component: TasksView },
    { path: '/training', name: 'training', component: TrainingView },
    { path: '/exercises', name: 'exercises', component: ExercisesView },
    { path: '/fitness', redirect: '/training' },
    { path: '/diet', name: 'diet', component: DietView },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
});
