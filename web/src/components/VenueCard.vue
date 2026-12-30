<script setup lang="ts">
import { computed } from "vue";
import {
  Bell,
  BellOff,
  CalendarPlus,
  ExternalLink,
  MapPin,
  Pencil,
  Trash2,
  AlertTriangle,
} from "lucide-vue-next";
import { CATEGORY_LABELS, type VenueItem } from "../types";
import { computeCountdown, downloadSingleVenueIcs, formatBjtDateTime } from "../utils/time";

const props = defineProps<{
  venue: VenueItem;
  nowMs: number;
  subscribed: boolean;
}>();

defineEmits<{
  (e: "toggle-subscribe", venue: VenueItem): void;
  (e: "edit-custom", venue: VenueItem): void;
  (e: "delete-custom", venue: VenueItem): void;
}>();

const countdown = computed(() => computeCountdown(props.venue, props.nowMs));

const accentBarClass = computed(() => {
  switch (countdown.value.tier) {
    case "sprint":
      return "bg-rose-500";
    case "warn":
      return "bg-amber-500";
    case "normal":
      return "bg-emerald-500";
    case "rolling":
      return "bg-indigo-500";
    default:
      return "bg-slate-300";
  }
});

const badgeClass = computed(() => {
  switch (countdown.value.tier) {
    case "sprint":
      return "bg-rose-100 text-rose-700 ring-1 ring-rose-300";
    case "warn":
      return "bg-amber-100 text-amber-800 ring-1 ring-amber-300";
    case "normal":
      return "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200";
    case "rolling":
      return "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200";
    case "tbd":
      return "bg-slate-100 text-slate-600 ring-1 ring-slate-200";
    default:
      return "bg-slate-100 text-slate-500 line-through";
  }
});

const ccfColorClass = computed(() => {
  const ccf = props.venue.rank?.ccf;
  if (ccf === "A" || ccf === "中文A") return "bg-rose-600 text-white";
  if (ccf === "B") return "bg-indigo-600 text-white";
  if (ccf === "C") return "bg-sky-600 text-white";
  return "bg-slate-700 text-white";
});
</script>

<template>
  <article
    class="group relative flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white shadow-sm transition hover:border-slate-300 hover:shadow-md"
    :class="{ 'opacity-70': countdown.tier === 'expired' }"
  >
    <div class="h-1 w-full" :class="accentBarClass" />

    <div class="flex flex-1 flex-col p-4">
      <!-- Top tags + Countdown pill -->
      <div class="flex flex-wrap items-start justify-between gap-2">
        <div class="flex flex-wrap items-center gap-1.5">
          <span
            v-if="venue.rank?.ccf"
            class="rounded-md px-2 py-0.5 text-[11px] font-bold tracking-wide"
            :class="ccfColorClass"
          >
            CCF-{{ venue.rank.ccf }}
          </span>
          <span
            v-if="venue.rank?.cas"
            class="rounded-md bg-violet-100 px-2 py-0.5 text-[11px] font-semibold text-violet-700"
          >
            中科院{{ venue.rank.cas }}
          </span>
          <span
            v-if="venue.rank?.label"
            class="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700"
          >
            {{ venue.rank.label }}
          </span>
          <span class="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
            {{ CATEGORY_LABELS[venue.category] }}
          </span>
          <span
            v-if="venue.is_custom"
            class="rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-700"
          >
            自定义网址
          </span>
        </div>

        <div class="shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold" :class="badgeClass">
          <span v-if="countdown.label && countdown.tier !== 'tbd' && countdown.tier !== 'rolling'" class="mr-1 opacity-80">
            {{ countdown.label }}
          </span>
          <span class="font-mono">{{ countdown.text }}</span>
        </div>
      </div>

      <!-- Title & Full Name -->
      <div class="mt-2.5">
        <h3 class="text-base font-bold leading-snug text-slate-900">
          {{ venue.name }}
          <span
            v-if="venue.track && !venue.is_rolling"
            class="ml-1.5 align-middle text-xs font-medium text-slate-500"
          >
            · {{ venue.track }}
          </span>
        </h3>
        <p class="mt-0.5 line-clamp-2 text-xs text-slate-500">
          {{ venue.full_name }}
        </p>
      </div>

      <!-- Sub-field chips -->
      <div v-if="venue.sub_fields.length" class="mt-2 flex flex-wrap gap-1">
        <span
          v-for="sf in venue.sub_fields"
          :key="sf"
          class="rounded bg-indigo-50/70 px-1.5 py-0.5 text-[11px] font-medium text-indigo-700"
        >
          #{{ sf }}
        </span>
      </div>

      <!-- Deadline details (Strictly Beijing Time UTC+8) -->
      <div class="mt-3 space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs">
        <template v-if="venue.is_rolling">
          <div class="flex items-center justify-between text-indigo-700">
            <span class="font-semibold">投稿周期</span>
            <span class="font-medium">全年滚动接收（无固定截稿日）</span>
          </div>
          <p class="text-[11px] text-slate-500">
            系统每日自动巡检该刊最新专刊 (Special Issue) 与 Journal-First 征文，发现截稿日后将自动提醒。
          </p>
        </template>

        <template v-else-if="venue.deadline_tbd">
          <div class="flex items-center justify-between text-slate-700">
            <span class="font-semibold">截稿时间</span>
            <span class="font-medium text-slate-500">{{ venue.estimated_month || "待官网公布 (TBD)" }}</span>
          </div>
          <div
            v-if="venue.is_custom && venue.parse_status === 'needs_review'"
            class="flex items-start gap-1.5 pt-1 text-[11px] text-amber-700"
          >
            <AlertTriangle class="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>暂未从该网址自动识别到日期，可点击下方“编辑”手动填写或等待云端再次抓取。</span>
          </div>
        </template>

        <template v-else>
          <div v-if="venue.abstract_deadline_bjt" class="flex flex-col sm:flex-row sm:items-center sm:justify-between">
            <span class="font-semibold text-rose-700">摘要截稿（北京时间）</span>
            <div class="text-left sm:text-right">
              <div class="font-mono font-bold text-slate-900">
                {{ formatBjtDateTime(venue.abstract_deadline_bjt) }}
              </div>
              <div v-if="venue.abstract_deadline_raw" class="text-[10px] text-slate-400">
                原：{{ venue.abstract_deadline_raw }}
              </div>
            </div>
          </div>

          <div
            v-if="venue.full_deadline_bjt"
            class="flex flex-col sm:flex-row sm:items-center sm:justify-between"
            :class="{ 'border-t border-slate-200/70 pt-1.5': venue.abstract_deadline_bjt }"
          >
            <span class="font-semibold text-slate-700">全文截稿（北京时间）</span>
            <div class="text-left sm:text-right">
              <div class="font-mono font-bold text-slate-900">
                {{ formatBjtDateTime(venue.full_deadline_bjt) }}
              </div>
              <div v-if="venue.full_deadline_raw" class="text-[10px] text-slate-400">
                原：{{ venue.full_deadline_raw }}
              </div>
            </div>
          </div>
        </template>
      </div>

      <!-- Location / Conference Date / Comment -->
      <div class="mt-2.5 space-y-1 text-xs text-slate-500">
        <div v-if="venue.conference_date || venue.place" class="flex items-center gap-1.5">
          <MapPin class="h-3.5 w-3.5 shrink-0 text-slate-400" />
          <span class="truncate">
            {{ [venue.conference_date, venue.place].filter(Boolean).join(" · ") }}
          </span>
        </div>
        <p v-if="venue.comment" class="line-clamp-2 text-[11px] leading-relaxed text-slate-500">
          {{ venue.comment }}
        </p>
      </div>

      <!-- Footer Action Row -->
      <div class="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
        <div class="flex items-center gap-1.5">
          <button
            v-if="!venue.is_rolling"
            type="button"
            class="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium transition"
            :class="
              subscribed
                ? 'bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            "
            @click="$emit('toggle-subscribe', venue)"
          >
            <Bell v-if="subscribed" class="h-3.5 w-3.5" />
            <BellOff v-else class="h-3.5 w-3.5" />
            <span>{{ subscribed ? "已开启提醒" : "未开启提醒" }}</span>
          </button>

          <button
            v-if="!venue.is_rolling && !venue.deadline_tbd"
            type="button"
            title="导出单条 .ics 日历文件"
            class="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1.5 text-xs text-slate-600 transition hover:bg-slate-100"
            @click="downloadSingleVenueIcs(venue)"
          >
            <CalendarPlus class="h-3.5 w-3.5" />
            <span class="hidden sm:inline">日历</span>
          </button>
        </div>

        <div class="flex items-center gap-1.5">
          <button
            v-if="venue.is_custom"
            type="button"
            title="编辑自定义网址与日期"
            class="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:border-indigo-300 hover:text-indigo-600"
            @click="$emit('edit-custom', venue)"
          >
            <Pencil class="h-3.5 w-3.5" />
          </button>
          <button
            v-if="venue.is_custom"
            type="button"
            title="删除该自定义条目"
            class="rounded-lg border border-slate-200 p-1.5 text-slate-500 transition hover:border-rose-300 hover:text-rose-600"
            @click="$emit('delete-custom', venue)"
          >
            <Trash2 class="h-3.5 w-3.5" />
          </button>
          <a
            v-if="venue.url"
            :href="venue.url"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white transition hover:bg-slate-700"
          >
            <span>官网</span>
            <ExternalLink class="h-3 w-3" />
          </a>
        </div>
      </div>
    </div>
  </article>
</template>
