import { computed, reactive } from 'vue';

export type MuscleGroup = 'chest' | 'back' | 'legs' | 'shoulders' | 'arms' | 'core';

export const MUSCLE_GROUP_LABELS: Record<MuscleGroup, string> = {
  chest: '胸部',
  back: '背部',
  legs: '腿部',
  shoulders: '肩部',
  arms: '手臂',
  core: '核心',
};

export type EquipmentType = '杠铃' | '哑铃' | '器械' | '自重' | '龙门架';

export interface ExerciseItem {
  id: string;
  name: string;
  muscleGroup: MuscleGroup;
  equipment: EquipmentType;
  targetMuscles: string;
  cues: string[];
  prWeight: number;
  prReps: number;
  prDate: string;
}

export interface WorkoutSet {
  id: string;
  weight: number;
  reps: number;
  completed: boolean;
}

export interface WorkoutExerciseLog {
  id: string;
  exerciseId: string;
  sets: WorkoutSet[];
}

export interface WorkoutTemplate {
  id: string;
  name: string;
  description: string;
  exerciseIds: string[];
}

export const WORKOUT_TEMPLATES: WorkoutTemplate[] = [
  {
    id: 'push',
    name: '推日 · 胸肩',
    description: '平板卧推 · 上斜哑铃 · 站姿推举',
    exerciseIds: ['bench-press', 'incline-db-press', 'ohp'],
  },
  {
    id: 'pull',
    name: '拉日 · 背部',
    description: '引体向上 · 俯身杠铃划船',
    exerciseIds: ['pull-up', 'barbell-row'],
  },
  {
    id: 'legs',
    name: '腿部与核心',
    description: '杠铃深蹲 · 罗马尼亚硬拉 · 绳索卷腹',
    exerciseIds: ['back-squat', 'rdl', 'cable-crunch'],
  },
];

const state = reactive<{
  exercises: ExerciseItem[];
  workoutLogs: WorkoutExerciseLog[];
}>({
  exercises: [
    {
      id: 'bench-press',
      name: '杠铃平板卧推',
      muscleGroup: 'chest',
      equipment: '杠铃',
      targetMuscles: '胸大肌中束、三角肌前束、肱三头肌',
      cues: [
        '肩胛骨后缩下沉，保持上背紧贴卧推凳，腰部自然微弓',
        '双脚踩实地面提供支撑，小臂全程垂直地面',
        '下放至下胸附近轻触后呼气推起，避免肘关节超伸锁死',
      ],
      prWeight: 85,
      prReps: 5,
      prDate: '2026-12-10',
    },
    {
      id: 'incline-db-press',
      name: '上斜哑铃卧推',
      muscleGroup: 'chest',
      equipment: '哑铃',
      targetMuscles: '胸大肌上束、三角肌前束',
      cues: [
        '凳背调节至 30°–45°，避免角度过大导致肩前束代偿',
        '大臂与躯干呈约 45°–60° 夹角，下放充分拉伸上胸',
        '顶端向内微收但哑铃不必相撞，保持胸肌张力',
      ],
      prWeight: 32,
      prReps: 8,
      prDate: '2026-12-08',
    },
    {
      id: 'pull-up',
      name: '引体向上',
      muscleGroup: 'back',
      equipment: '自重',
      targetMuscles: '背阔肌、大圆肌、肱二头肌',
      cues: [
        '握距略宽于肩，启动前先沉肩再屈肘拉起',
        '想象将手肘向身体两侧下方拉向髋部，胸部迎向横杠',
        '下放控制 2 秒，底部不必完全耸肩卸力',
      ],
      prWeight: 15,
      prReps: 6,
      prDate: '2026-12-12',
    },
    {
      id: 'barbell-row',
      name: '俯身杠铃划船',
      muscleGroup: 'back',
      equipment: '杠铃',
      targetMuscles: '背阔肌、菱形肌、斜方肌中下束',
      cues: [
        '屈髋俯身约 45°，核心收紧保持脊柱中立',
        '沿大腿前侧将杠铃拉向肚脐附近，顶峰停顿 1 秒',
        '避免借助身体大幅度晃动借力',
      ],
      prWeight: 75,
      prReps: 8,
      prDate: '2026-12-05',
    },
    {
      id: 'back-squat',
      name: '杠铃深蹲',
      muscleGroup: 'legs',
      equipment: '杠铃',
      targetMuscles: '股四头肌、臀大肌、核心肌群',
      cues: [
        '双脚略宽于肩，脚尖外展 15°–30°，膝盖顺脚尖方向打开',
        '吸气核心撑紧，屈髋屈膝同步下蹲至大腿平行地面',
        '足底三角区发力蹬地起身，保持重心稳定在足中',
      ],
      prWeight: 110,
      prReps: 5,
      prDate: '2026-12-14',
    },
    {
      id: 'rdl',
      name: '罗马尼亚硬拉 (RDL)',
      muscleGroup: 'legs',
      equipment: '杠铃',
      targetMuscles: '腘绳肌、臀大肌、竖脊肌',
      cues: [
        '微屈膝并锁定膝角，专注向后推髋（髋铰链）',
        '杠铃紧贴大腿与小腿前侧下放至小腿中上段',
        '臀部发力向前顶髋站直，避免腰椎反弓',
      ],
      prWeight: 95,
      prReps: 8,
      prDate: '2026-12-09',
    },
    {
      id: 'ohp',
      name: '站姿杠铃推举',
      muscleGroup: 'shoulders',
      equipment: '杠铃',
      targetMuscles: '三角肌前中束、斜方肌上束、核心',
      cues: [
        '臀部与核心全程收紧，避免腰椎过度反弓',
        '杠铃从锁骨上方垂直向上推起，过顶时头部微前探',
        '小臂垂直地面，顶端肩胛顺势上伸',
      ],
      prWeight: 52.5,
      prReps: 5,
      prDate: '2026-12-11',
    },
    {
      id: 'cable-crunch',
      name: '跪姿绳索卷腹',
      muscleGroup: 'core',
      equipment: '龙门架',
      targetMuscles: '腹直肌',
      cues: [
        '保持髋部角度固定，不要坐向脚后跟借力',
        '利用脊柱屈曲将肋骨拉向骨盆，呼气挤压腹部 1 秒',
      ],
      prWeight: 40,
      prReps: 15,
      prDate: '2026-12-06',
    },
  ],
  workoutLogs: [
    {
      id: 'log-1',
      exerciseId: 'bench-press',
      sets: [
        { id: 's-1', weight: 70, reps: 8, completed: true },
        { id: 's-2', weight: 80, reps: 6, completed: true },
        { id: 's-3', weight: 85, reps: 5, completed: false },
      ],
    },
    {
      id: 'log-2',
      exerciseId: 'incline-db-press',
      sets: [
        { id: 's-4', weight: 28, reps: 10, completed: true },
        { id: 's-5', weight: 30, reps: 8, completed: false },
      ],
    },
  ],
});

export function useFitnessStore() {
  const exerciseMap = computed(() => {
    const map = new Map<string, ExerciseItem>();
    for (const ex of state.exercises) {
      map.set(ex.id, ex);
    }
    return map;
  });

  function isSetPr(exercise: ExerciseItem | undefined, weight: number, reps: number) {
    if (!exercise || weight <= 0 || reps <= 0) return false;
    return (
      weight > exercise.prWeight ||
      (weight === exercise.prWeight && reps > exercise.prReps)
    );
  }

  function addCustomExercise(input: {
    name: string;
    muscleGroup: MuscleGroup;
    equipment: EquipmentType;
    targetMuscles: string;
    cues: string[];
  }): ExerciseItem {
    const created: ExerciseItem = {
      id: `custom-${Date.now()}`,
      name: input.name,
      muscleGroup: input.muscleGroup,
      equipment: input.equipment,
      targetMuscles: input.targetMuscles || MUSCLE_GROUP_LABELS[input.muscleGroup],
      cues: input.cues.length > 0 ? input.cues : ['保持核心收紧，控制离心下放节奏'],
      prWeight: 0,
      prReps: 0,
      prDate: '-',
    };
    state.exercises.unshift(created);
    return created;
  }

  function addExerciseToWorkout(exerciseId: string) {
    const ex = exerciseMap.value.get(exerciseId);
    const defaultWeight = ex && ex.prWeight > 0 ? Math.round(ex.prWeight * 0.8) : 20;
    state.workoutLogs.push({
      id: `log-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
      exerciseId,
      sets: [
        {
          id: `s-${Date.now()}-1`,
          weight: defaultWeight,
          reps: ex && ex.prReps > 0 ? ex.prReps : 8,
          completed: false,
        },
      ],
    });
  }

  function applyTemplate(template: WorkoutTemplate) {
    state.workoutLogs = template.exerciseIds.map((exerciseId, idx) => {
      const ex = exerciseMap.value.get(exerciseId);
      const defaultWeight = ex && ex.prWeight > 0 ? Math.round(ex.prWeight * 0.8) : 20;
      const defaultReps = ex && ex.prReps > 0 ? ex.prReps : 8;
      return {
        id: `log-${Date.now()}-${idx}`,
        exerciseId,
        sets: [
          { id: `s-${Date.now()}-${idx}-1`, weight: defaultWeight, reps: defaultReps, completed: false },
          { id: `s-${Date.now()}-${idx}-2`, weight: defaultWeight, reps: defaultReps, completed: false },
        ],
      };
    });
  }

  function addSet(logId: string) {
    const log = state.workoutLogs.find((l) => l.id === logId);
    if (!log) return;
    const last = log.sets[log.sets.length - 1];
    log.sets.push({
      id: `s-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      weight: last ? last.weight : 20,
      reps: last ? last.reps : 10,
      completed: false,
    });
  }

  function removeSet(logId: string, setId: string) {
    const log = state.workoutLogs.find((l) => l.id === logId);
    if (!log) return;
    log.sets = log.sets.filter((s) => s.id !== setId);
    if (log.sets.length === 0) {
      state.workoutLogs = state.workoutLogs.filter((l) => l.id !== logId);
    }
  }

  return {
    state,
    exerciseMap,
    isSetPr,
    addCustomExercise,
    addExerciseToWorkout,
    applyTemplate,
    addSet,
    removeSet,
  };
}
