import { createRouter, createWebHistory } from 'vue-router';
import AiImportView from '../views/AiImportView.vue';
import DietView from '../views/DietView.vue';
import ExerciseDetailView from '../views/ExerciseDetailView.vue';
import ExercisesView from '../views/ExercisesView.vue';
import StartTrainingView from '../views/StartTrainingView.vue';
import TasksView from '../views/TasksView.vue';
import TrainingView from '../views/TrainingView.vue';

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'start-training', component: StartTrainingView },
    { path: '/tasks', name: 'tasks', component: TasksView },
    { path: '/training', name: 'training', component: TrainingView },
    { path: '/exercises', name: 'exercises', component: ExercisesView },
    { path: '/exercises/:id', name: 'exercise-detail', component: ExerciseDetailView },
    { path: '/fitness', redirect: '/' },
    { path: '/diet', name: 'diet', component: DietView },
    { path: '/ai-import', name: 'ai-import', component: AiImportView },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
});
