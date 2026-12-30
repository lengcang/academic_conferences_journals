<script setup lang="ts">
import { CalendarClock, Download, Plus, RefreshCw, Settings2 } from "lucide-vue-next";

defineProps<{
  nowBjtText: string;
  lastSyncBjt: string;
  loading: boolean;
  canInstallPwa: boolean;
}>();

defineEmits<{
  (e: "add-custom"): void;
  (e: "open-settings"): void;
  (e: "refresh"): void;
  (e: "install-pwa"): void;
}>();
</script>

<template>
  <header class="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-900 text-white shadow-sm">
    <div class="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
      <div class="flex min-w-0 items-center gap-3">
        <div
          class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-sky-400 shadow-md shadow-indigo-500/20"
        >
          <CalendarClock class="h-5 w-5 text-white" />
        </div>
        <div class="min-w-0">
          <h1 class="truncate text-base font-bold tracking-tight sm:text-lg">
            软工与测试 · 会议刊物截稿看板
          </h1>
          <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-300">
            <span class="inline-flex items-center gap-1 font-mono text-sky-300">
              <span class="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
              北京时间 {{ nowBjtText }}
            </span>
            <span v-if="lastSyncBjt" class="hidden text-slate-400 sm:inline">
              · 云端同步：{{ lastSyncBjt }}
            </span>
          </div>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-2">
        <button
          v-if="canInstallPwa"
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg border border-sky-400/40 bg-sky-500/15 px-2.5 py-1.5 text-xs font-medium text-sky-200 transition hover:bg-sky-500/25"
          @click="$emit('install-pwa')"
        >
          <Download class="h-3.5 w-3.5" />
          <span class="hidden sm:inline">安装到桌面</span>
        </button>

        <button
          type="button"
          class="inline-flex items-center gap-1.5 rounded-lg bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-400 active:scale-[0.98] sm:text-sm"
          @click="$emit('add-custom')"
        >
          <Plus class="h-4 w-4" />
          <span>添加网址</span>
        </button>

        <button
          type="button"
          title="刷新最新数据"
          class="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 transition hover:border-slate-600 hover:text-white"
          @click="$emit('refresh')"
        >
          <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
        </button>

        <button
          type="button"
          title="推送与数据源设置"
          class="rounded-lg border border-slate-700 bg-slate-800 p-2 text-slate-300 transition hover:border-slate-600 hover:text-white"
          @click="$emit('open-settings')"
        >
          <Settings2 class="h-4 w-4" />
        </button>
      </div>
    </div>
  </header>
</template>
