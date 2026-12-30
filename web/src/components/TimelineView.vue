<script setup lang="ts">
import { computed } from "vue";
import { ExternalLink } from "lucide-vue-next";
import type { VenueItem } from "../types";
import { computeCountdown, formatBjtDateTime } from "../utils/time";

const props = defineProps<{
  venues: VenueItem[];
  nowMs: number;
}>();

interface MonthBucket {
  monthKey: string;
  monthLabel: string;
  entries: Array<{ venue: VenueItem; deadlineIso: string; kindLabel: string; daysLeft: number | null }>;
}

const buckets = computed<MonthBucket[]>(() => {
  const map = new Map<string, MonthBucket>();

  for (const v of props.venues) {
    if (v.is_rolling || v.deadline_tbd) continue;
    const cd = computeCountdown(v, props.nowMs);
    if (!cd.activeIso || cd.tier === "expired") continue;

    const bjtStr = formatBjtDateTime(cd.activeIso); // YYYY-MM-DD HH:MM
    const ym = bjtStr.slice(0, 7);
    const [y, m] = ym.split("-");
    const label = `${y} 年 ${Number(m)} 月`;

    if (!map.has(ym)) {
      map.set(ym, { monthKey: ym, monthLabel: label, entries: [] });
    }
    map.get(ym)!.entries.push({
      venue: v,
      deadlineIso: cd.activeIso,
      kindLabel: cd.label.replace("距", ""),
      daysLeft: cd.daysLeft,
    });
  }

  return Array.from(map.values())
    .sort((a, b) => a.monthKey.localeCompare(b.monthKey))
    .map((b) => ({
      ...b,
      entries: b.entries.sort((x, y) => Date.parse(x.deadlineIso) - Date.parse(y.deadlineIso)),
    }));
});
</script>

<template>
  <section class="space-y-4">
    <div v-if="!buckets.length" class="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
      当前筛选条件下暂无已确定日期的未来截稿事件。
    </div>

    <div
      v-for="bucket in buckets"
      :key="bucket.monthKey"
      class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
    >
      <div class="flex items-center justify-between border-b border-slate-100 bg-slate-50/80 px-4 py-2.5">
        <h3 class="text-sm font-bold text-slate-900">{{ bucket.monthLabel }}</h3>
        <span class="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
          {{ bucket.entries.length }} 个截稿节点
        </span>
      </div>

      <div class="divide-y divide-slate-100">
        <div
          v-for="entry in bucket.entries"
          :key="entry.venue.id"
          class="flex flex-col justify-between gap-2 px-4 py-3 transition hover:bg-slate-50 sm:flex-row sm:items-center"
        >
          <div class="flex min-w-0 items-center gap-3">
            <div class="w-28 shrink-0 font-mono text-xs font-bold text-slate-800">
              {{ formatBjtDateTime(entry.deadlineIso).slice(5) }}
              <span class="block text-[10px] font-normal text-slate-400">北京时间 · {{ entry.kindLabel }}</span>
            </div>
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-1.5">
                <span class="font-bold text-slate-900">{{ entry.venue.name }}</span>
                <span
                  v-if="entry.venue.rank?.ccf"
                  class="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold text-white"
                >
                  CCF-{{ entry.venue.rank.ccf }}
                </span>
                <span class="text-xs text-slate-500">{{ entry.venue.track }}</span>
              </div>
              <p class="truncate text-xs text-slate-500">{{ entry.venue.full_name }}</p>
            </div>
          </div>

          <div class="flex shrink-0 items-center justify-between gap-3 sm:justify-end">
            <span
              class="rounded-full px-2.5 py-0.5 font-mono text-xs font-semibold"
              :class="
                (entry.daysLeft ?? 99) <= 7
                  ? 'bg-rose-100 text-rose-700'
                  : (entry.daysLeft ?? 99) <= 30
                    ? 'bg-amber-100 text-amber-800'
                    : 'bg-emerald-50 text-emerald-700'
              "
            >
              剩 {{ Math.max(1, Math.ceil(entry.daysLeft ?? 0)) }} 天
            </span>
            <a
              v-if="entry.venue.url"
              :href="entry.venue.url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
            >
              官网
              <ExternalLink class="h-3.5 w-3.5" />
            </a>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
