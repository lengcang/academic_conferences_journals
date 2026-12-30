<script setup lang="ts">
import { AlarmClock, BellRing, BookmarkPlus, Flame, Layers } from "lucide-vue-next";

defineProps<{
  sprintCount: number;
  warnCount: number;
  upcoming90Count: number;
  subscribedCount: number;
  customCount: number;
  activeQuickFilter: string;
}>();

defineEmits<{
  (e: "select-quick", key: string): void;
}>();
</script>

<template>
  <section class="grid grid-cols-2 gap-2.5 sm:grid-cols-5 sm:gap-3">
    <button
      type="button"
      class="flex flex-col justify-between rounded-xl border p-3 text-left transition"
      :class="
        activeQuickFilter === 'sprint'
          ? 'border-rose-500 bg-rose-50 ring-2 ring-rose-200'
          : 'border-slate-200 bg-white hover:border-rose-300'
      "
      @click="$emit('select-quick', activeQuickFilter === 'sprint' ? 'all' : 'sprint')"
    >
      <div class="flex items-center justify-between text-xs font-medium text-rose-600">
        <span>7天内冲刺</span>
        <Flame class="h-4 w-4" />
      </div>
      <div class="mt-2 flex items-baseline gap-1.5">
        <span class="font-mono text-2xl font-bold text-slate-900">{{ sprintCount }}</span>
        <span class="text-xs text-slate-500">项</span>
      </div>
    </button>

    <button
      type="button"
      class="flex flex-col justify-between rounded-xl border p-3 text-left transition"
      :class="
        activeQuickFilter === 'warn'
          ? 'border-amber-500 bg-amber-50 ring-2 ring-amber-200'
          : 'border-slate-200 bg-white hover:border-amber-300'
      "
      @click="$emit('select-quick', activeQuickFilter === 'warn' ? 'all' : 'warn')"
    >
      <div class="flex items-center justify-between text-xs font-medium text-amber-600">
        <span>30天内预警</span>
        <AlarmClock class="h-4 w-4" />
      </div>
      <div class="mt-2 flex items-baseline gap-1.5">
        <span class="font-mono text-2xl font-bold text-slate-900">{{ warnCount }}</span>
        <span class="text-xs text-slate-500">项</span>
      </div>
    </button>

    <button
      type="button"
      class="flex flex-col justify-between rounded-xl border p-3 text-left transition"
      :class="
        activeQuickFilter === '90d'
          ? 'border-sky-500 bg-sky-50 ring-2 ring-sky-200'
          : 'border-slate-200 bg-white hover:border-sky-300'
      "
      @click="$emit('select-quick', activeQuickFilter === '90d' ? 'all' : '90d')"
    >
      <div class="flex items-center justify-between text-xs font-medium text-sky-600">
        <span>90天筹备中</span>
        <Layers class="h-4 w-4" />
      </div>
      <div class="mt-2 flex items-baseline gap-1.5">
        <span class="font-mono text-2xl font-bold text-slate-900">{{ upcoming90Count }}</span>
        <span class="text-xs text-slate-500">项</span>
      </div>
    </button>

    <button
      type="button"
      class="flex flex-col justify-between rounded-xl border p-3 text-left transition"
      :class="
        activeQuickFilter === 'subscribed'
          ? 'border-indigo-500 bg-indigo-50 ring-2 ring-indigo-200'
          : 'border-slate-200 bg-white hover:border-indigo-300'
      "
      @click="$emit('select-quick', activeQuickFilter === 'subscribed' ? 'all' : 'subscribed')"
    >
      <div class="flex items-center justify-between text-xs font-medium text-indigo-600">
        <span>已开启推送</span>
        <BellRing class="h-4 w-4" />
      </div>
      <div class="mt-2 flex items-baseline gap-1.5">
        <span class="font-mono text-2xl font-bold text-slate-900">{{ subscribedCount }}</span>
        <span class="text-xs text-slate-500">项</span>
      </div>
    </button>

    <button
      type="button"
      class="col-span-2 flex flex-col justify-between rounded-xl border p-3 text-left transition sm:col-span-1"
      :class="
        activeQuickFilter === 'custom'
          ? 'border-emerald-500 bg-emerald-50 ring-2 ring-emerald-200'
          : 'border-slate-200 bg-white hover:border-emerald-300'
      "
      @click="$emit('select-quick', activeQuickFilter === 'custom' ? 'all' : 'custom')"
    >
      <div class="flex items-center justify-between text-xs font-medium text-emerald-600">
        <span>自定义网址</span>
        <BookmarkPlus class="h-4 w-4" />
      </div>
      <div class="mt-2 flex items-baseline gap-1.5">
        <span class="font-mono text-2xl font-bold text-slate-900">{{ customCount }}</span>
        <span class="text-xs text-slate-500">条</span>
      </div>
    </button>
  </section>
</template>
