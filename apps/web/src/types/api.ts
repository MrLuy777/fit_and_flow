export type ApiSuccess<T> = {
  ok: true;
  data: T;
};

export type ApiError = {
  ok: false;
  error: {
    code: string;
    message: string;
  };
};

export type ApiResponse<T> = ApiSuccess<T> | ApiError;

export interface SystemInfo {
  name: string;
  version: string;
  backend: string;
  port: number;
  lanUrls: string[];
  uptimeSeconds: number;
  dbPath: string;
}

export type TaskCategory = 'daily' | 'fitness' | 'diet' | 'other';

export interface TaskItem {
  id: number;
  userId: number;
  title: string;
  category: TaskCategory;
  completed: boolean;
  dueDate: string | null;
  createdAt: string;
  updatedAt: string;
}
