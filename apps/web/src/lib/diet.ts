import { apiRequest, apiUpload } from './api';
import type {
  AiEstimateMealResult,
  AiParseDietTextResult,
  BasisType,
  BodyWeightHistory,
  BodyWeightItem,
  DietDailySummary,
  DietGoal,
  DietLogItem,
  FoodCategory,
  FoodImportResult,
  FoodItem,
  MealType,
  TrafficLight,
  WeightRange,
} from '../types/api';

export const FOOD_CATEGORY_LABELS: Record<FoodCategory, string> = {
  grain: '谷物主食',
  protein: '肉蛋蛋白',
  dairy: '乳制品',
  snack: '零食点心',
  beverage: '饮品',
  fruit_veg: '果蔬',
  condiment: '调味品',
  meal: '熟食餐品',
  other: '其他',
};

export const FOOD_CATEGORIES: FoodCategory[] = [
  'grain',
  'protein',
  'dairy',
  'snack',
  'beverage',
  'fruit_veg',
  'condiment',
  'meal',
  'other',
];

export const BASIS_TYPE_LABELS: Record<BasisType, string> = {
  per_100g: '每 100g',
  per_100ml: '每 100ml',
  per_serving: '每份',
};

export const TRAFFIC_LIGHTS: TrafficLight[] = ['green', 'yellow', 'red'];

export const TRAFFIC_LIGHT_META: Record<
  TrafficLight,
  {
    label: string;
    shortLabel: string;
    hint: string;
    dotClass: string;
    badgeClass: string;
    activePillClass: string;
  }
> = {
  green: {
    label: '绿灯 · 推荐',
    shortLabel: '绿灯',
    hint: '低卡 / 低脂 / 高蛋白',
    dotClass: 'bg-emerald-500',
    badgeClass: 'bg-emerald-50 text-emerald-700 border border-emerald-200/80 hover:bg-emerald-100',
    activePillClass: 'bg-emerald-600 text-white',
  },
  yellow: {
    label: '黄灯 · 适量',
    shortLabel: '黄灯',
    hint: '常规营养 / 适量食用',
    dotClass: 'bg-amber-400',
    badgeClass: 'bg-amber-50 text-amber-700 border border-amber-200/80 hover:bg-amber-100',
    activePillClass: 'bg-amber-500 text-white',
  },
  red: {
    label: '红灯 · 少吃',
    shortLabel: '红灯',
    hint: '高热 / 高糖 / 高脂 / 高钠',
    dotClass: 'bg-rose-500',
    badgeClass: 'bg-rose-50 text-rose-700 border border-rose-200/80 hover:bg-rose-100',
    activePillClass: 'bg-rose-600 text-white',
  },
};

export function nextTrafficLight(current: TrafficLight): TrafficLight {
  if (current === 'green') return 'yellow';
  if (current === 'yellow') return 'red';
  return 'green';
}

export const MEAL_TYPE_LABELS: Record<MealType, string> = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '加餐',
};

export const MEAL_TYPES: MealType[] = ['breakfast', 'lunch', 'dinner', 'snack'];

export function getTodayIsoDate(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split('-').map(Number);
  const dt = new Date(y, (m || 1) - 1, d || 1);
  dt.setDate(dt.getDate() + deltaDays);
  const ny = dt.getFullYear();
  const nm = String(dt.getMonth() + 1).padStart(2, '0');
  const nd = String(dt.getDate()).padStart(2, '0');
  return `${ny}-${nm}-${nd}`;
}

export function formatBasisLabel(food: FoodItem): string {
  if (food.basisType === 'per_100g' && food.basisAmount === 100 && food.basisUnit === 'g') {
    return '每 100g';
  }
  if (food.basisType === 'per_100ml' && food.basisAmount === 100 && food.basisUnit === 'ml') {
    return '每 100ml';
  }
  return `每 ${food.basisAmount}${food.basisUnit}`;
}

export function previewIntakeNutrition(food: FoodItem, amount: number, unit: string) {
  const basisAmount = food.basisAmount > 0 ? food.basisAmount : 100;
  const cleanUnit = (unit || food.basisUnit || 'g').trim();

  let ratio = 1;
  if (cleanUnit === 'g' || cleanUnit === 'ml') {
    if (food.basisType === 'per_100g' || food.basisType === 'per_100ml') {
      ratio = amount / basisAmount;
    } else if (food.basisUnit === 'g' || food.basisUnit === 'ml') {
      ratio = amount / basisAmount;
    } else if (food.servingSize && food.servingSize > 0) {
      ratio = amount / food.servingSize;
    } else {
      ratio = amount / basisAmount;
    }
  } else if (food.basisType === 'per_serving') {
    if (food.basisUnit === 'g' || food.basisUnit === 'ml') {
      ratio = amount;
    } else {
      ratio = amount / basisAmount;
    }
  } else if (food.servingSize && food.servingSize > 0) {
    ratio = (amount * food.servingSize) / basisAmount;
  } else {
    ratio = amount;
  }

  ratio = Math.max(0, ratio);
  return {
    calories: Math.round(food.calories * ratio * 10) / 10,
    proteinG: Math.round(food.proteinG * ratio * 10) / 10,
    fatG: Math.round(food.fatG * ratio * 10) / 10,
    carbsG: Math.round(food.carbsG * ratio * 10) / 10,
  };
}

export function listFoods(params?: {
  q?: string;
  category?: FoodCategory;
  trafficLight?: TrafficLight;
}) {
  const qs = new URLSearchParams();
  if (params?.q) qs.set('q', params.q);
  if (params?.category) qs.set('category', params.category);
  if (params?.trafficLight) qs.set('trafficLight', params.trafficLight);
  const query = qs.toString();
  return apiRequest<FoodItem[]>(`/api/foods${query ? `?${query}` : ''}`);
}

export function importFoodFromImage(payload: {
  file: File;
  hintName?: string;
  autoLog?: boolean;
  logDate?: string;
  mealType?: MealType;
  amount?: number | null;
  unit?: string;
}) {
  const form = new FormData();
  form.append('file', payload.file);
  if (payload.hintName) form.append('hintName', payload.hintName);
  form.append('autoLog', String(payload.autoLog ?? false));
  if (payload.logDate) form.append('logDate', payload.logDate);
  if (payload.mealType) form.append('mealType', payload.mealType);
  if (payload.amount != null && payload.amount > 0) {
    form.append('amount', String(payload.amount));
  }
  if (payload.unit) form.append('unit', payload.unit);
  return apiUpload<FoodImportResult>('/api/foods/import-image', form);
}

export function createFood(payload: {
  name: string;
  brand?: string;
  category: FoodCategory;
  trafficLight?: TrafficLight;
  basisType: BasisType;
  basisAmount: number;
  basisUnit: string;
  servingSize?: number | null;
  servingUnit?: string;
  energyKj?: number | null;
  calories?: number | null;
  proteinG: number;
  fatG: number;
  carbsG: number;
  fiberG?: number | null;
  sugarG?: number | null;
  sodiumMg?: number | null;
  notes?: string;
}) {
  return apiRequest<FoodItem>('/api/foods', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateFood(
  foodId: number,
  payload: Partial<{
    name: string;
    brand: string;
    category: FoodCategory;
    trafficLight: TrafficLight;
    basisType: BasisType;
    basisAmount: number;
    basisUnit: string;
    servingSize: number | null;
    servingUnit: string;
    energyKj: number | null;
    calories: number | null;
    proteinG: number;
    fatG: number;
    carbsG: number;
    fiberG: number | null;
    sugarG: number | null;
    sodiumMg: number | null;
    notes: string;
  }>
) {
  return apiRequest<FoodItem>(`/api/foods/${foodId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function reanalyzeFood(foodId: number, hintName = '') {
  return apiRequest<FoodItem>(`/api/foods/${foodId}/reanalyze`, {
    method: 'POST',
    body: JSON.stringify({ hintName }),
  });
}

export function deleteFood(foodId: number) {
  return apiRequest<{ deleted: boolean }>(`/api/foods/${foodId}`, {
    method: 'DELETE',
  });
}

export const WEIGHT_RANGE_OPTIONS: Array<{ key: WeightRange; label: string }> = [
  { key: '7d', label: '7天' },
  { key: '15d', label: '15天' },
  { key: '30d', label: '30天' },
  { key: '90d', label: '90天' },
  { key: '1y', label: '1年' },
  { key: 'all', label: '全部' },
];

export const MACRO_PLAN_PRESETS = [
  {
    name: '减脂高蛋白',
    proteinPerKg: 2.0,
    carbsPerKg: 2.0,
    fatPerKg: 0.7,
    hint: '热量缺口期保护肌肉',
  },
  {
    name: '标准均衡方案',
    proteinPerKg: 1.8,
    carbsPerKg: 3.0,
    fatPerKg: 0.8,
    hint: '日常保持与训练恢复',
  },
  {
    name: '增肌充碳方案',
    proteinPerKg: 2.0,
    carbsPerKg: 4.5,
    fatPerKg: 0.9,
    hint: '高训练量或增肌期',
  },
];

export function getDietSummary(targetDate?: string) {
  const qs = targetDate ? `?date=${encodeURIComponent(targetDate)}` : '';
  return apiRequest<DietDailySummary>(`/api/diet/summary${qs}`);
}

export function listBodyWeights(rangeKey: WeightRange = '30d', endDate?: string) {
  const qs = new URLSearchParams({ range: rangeKey });
  if (endDate) qs.set('endDate', endDate);
  return apiRequest<BodyWeightHistory>(`/api/diet/weights?${qs.toString()}`);
}

export function upsertBodyWeight(payload: {
  weightKg: number;
  logDate?: string;
  notes?: string;
}) {
  return apiRequest<BodyWeightItem>('/api/diet/weights', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function deleteBodyWeight(weightId: number) {
  return apiRequest<{ deleted: boolean }>(`/api/diet/weights/${weightId}`, {
    method: 'DELETE',
  });
}

export function updateDietGoals(payload: {
  planName?: string;
  proteinPerKg?: number;
  carbsPerKg?: number;
  fatPerKg?: number;
  useWeightPlan?: boolean;
  caloriesTarget?: number;
  proteinGTarget?: number;
  carbsGTarget?: number;
  fatGTarget?: number;
}) {
  return apiRequest<DietGoal>('/api/diet/goals', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function createDietLog(payload: {
  logDate: string;
  mealType: MealType;
  foodId?: number;
  foodName?: string;
  amount: number;
  unit: string;
  calories?: number;
  proteinG?: number;
  fatG?: number;
  carbsG?: number;
  fiberG?: number | null;
  sodiumMg?: number | null;
  notes?: string;
}) {
  return apiRequest<DietLogItem>('/api/diet/logs', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateDietLog(
  logId: number,
  payload: Partial<{
    mealType: MealType;
    amount: number;
    unit: string;
    notes: string;
  }>
) {
  return apiRequest<DietLogItem>(`/api/diet/logs/${logId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function deleteDietLog(logId: number) {
  return apiRequest<{ deleted: boolean }>(`/api/diet/logs/${logId}`, {
    method: 'DELETE',
  });
}

export function batchCreateDietLogs(payload: {
  logDate: string;
  mealType: MealType;
  items: Array<{
    foodId?: number | null;
    foodName: string;
    amount: number;
    unit: string;
    calories: number;
    proteinG: number;
    fatG: number;
    carbsG: number;
    notes?: string;
    saveToLibrary?: boolean;
  }>;
}) {
  return apiRequest<DietLogItem[]>('/api/diet/logs/batch', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function aiEstimateMealImage(file: File, hintText = '') {
  const form = new FormData();
  form.append('file', file);
  if (hintText.trim()) form.append('hintText', hintText.trim());
  return apiUpload<AiEstimateMealResult>('/api/diet/ai-estimate-image', form);
}

export function aiParseDietText(text: string) {
  return apiRequest<AiParseDietTextResult>('/api/diet/ai-parse-text', {
    method: 'POST',
    body: JSON.stringify({ text }),
  });
}
