<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { CalendarDays, LayoutGrid, Plus, Search, SlidersHorizontal } from "lucide-vue-next";
import CustomVenueModal from "./components/CustomVenueModal.vue";
import HeaderBar from "./components/HeaderBar.vue";
import SettingsDrawer from "./components/SettingsDrawer.vue";
import StatsStrip from "./components/StatsStrip.vue";
import TimelineView from "./components/TimelineView.vue";
import VenueCard from "./components/VenueCard.vue";
import type {
  CategoryType,
  CustomVenueForm,
  HealthResponse,
  ReminderPolicy,
  VenueItem,
} from "./types";
import {
  deleteCustomVenue,
  fetchDeadlines,
  fetchHealth,
  fetchSubscriptions,
  saveCustomVenue,
  saveSubscriptions,
} from "./utils/api";
import { computeCountdown, formatBjtDateTime } from "./utils/time";

const venues = ref<VenueItem[]>([]);
const lastSyncBjt = ref("");
const kvConnected = ref(false);
const loading = ref(false);
const savingCustom = ref(false);

const subscriptionOverrides = ref<Record<string, boolean>>({});
const reminderPolicy = ref<ReminderPolicy>({
  remind_abstract_30d: true,
  remind_full_30d: true,
  remind_7d_sprint: true,
  remind_deadline_change: true,
});
const health = ref<HealthResponse>({ generated_at_bjt: "", sources: [] });

// Filters & UI state
const activeCategory = ref<"all" | CategoryType>("all");
const activeQuickFilter = ref<string>("all");
const activeSubField = ref<string>("all");
const activeRank = ref<string>("all");
const hideExpired = ref(true);
const searchQuery = ref("");
const viewMode = ref<"cards" | "timeline">("cards");

const modalOpen = ref(false);
const editingVenue = ref<VenueItem | null>(null);
const settingsOpen = ref(false);
const toastText = ref("");
const toastIsError = ref(false);

// Live Beijing Time clock (ticks every second)
const nowMs = ref(Date.now());
let timerHandle: number | null = null;

// Android / Desktop PWA install prompt
const deferredInstallPrompt = ref<any>(null);

const nowBjtText = computed(() => formatBjtDateTime(new Date(nowMs.value), true));

const CATEGORY_TABS: Array<{ key: "all" | CategoryType; label: string }> = [
  { key: "all", label: "全部收录" },
  { key: "intl_conf", label: "国际学术会议" },
  { key: "intl_journal_si", label: "国际期刊专刊" },
  { key: "domestic_cn", label: "国内会议与期刊" },
  { key: "industry_testing", label: "测试行业大会" },
  { key: "intl_journal_rolling", label: "常年征稿期刊" },
];

const SUB_FIELD_FILTERS = ["all", "软件测试", "软件工程", "程序分析与验证", "AI4SE", "工程实践"];
const RANK_FILTERS = ["all", "A", "B", "C", "中文A"];

function showToast(msg: string, isError = false) {
  toastText.value = msg;
  toastIsError.value = isError;
  window.setTimeout(() => {
    if (toastText.value === msg) toastText.value = "";
  }, 3600);
}

function isVenueSubscribed(v: VenueItem): boolean {
  if (v.is_rolling) return false;
  if (v.id in subscriptionOverrides.value) return Boolean(subscriptionOverrides.value[v.id]);
  return v.is_custom ? true : Boolean(v.default_subscribed);
}

async function loadAllData() {
  loading.value = true;
  try {
    const [dlResp, subResp, healthResp] = await Promise.all([
      fetchDeadlines(),
      fetchSubscriptions(),
      fetchHealth(),
    ]);
    venues.value = dlResp.venues || [];
    lastSyncBjt.value = dlResp.generated_at_bjt ? formatBjtDateTime(dlResp.generated_at_bjt) : "";
    kvConnected.value = Boolean(dlResp.kv_connected || subResp.kv_connected);
    subscriptionOverrides.value = subResp.subscriptions || {};
    reminderPolicy.value = subResp.policy;
    health.value = healthResp;
  } catch (err: any) {
    showToast(err?.message || "加载数据失败", true);
  } finally {
    loading.value = false;
  }
}

// KPI stats
const stats = computed(() => {
  let sprint = 0;
  let warn = 0;
  let upcoming90 = 0;
  let subscribed = 0;
  let custom = 0;

  for (const v of venues.value) {
    if (v.is_custom) custom++;
    if (isVenueSubscribed(v)) subscribed++;
    const cd = computeCountdown(v, nowMs.value);
    if (cd.tier === "sprint") sprint++;
    if (cd.tier === "warn" || cd.tier === "sprint") warn++;
    if (cd.daysLeft !== null && cd.daysLeft > 0 && cd.daysLeft <= 90) upcoming90++;
  }
  return { sprint, warn, upcoming90, subscribed, custom };
});

const filteredVenues = computed(() => {
  const q = searchQuery.value.trim().toLowerCase();

  return venues.value
    .filter((v) => {
      if (activeCategory.value !== "all" && v.category !== activeCategory.value) return false;

      const cd = computeCountdown(v, nowMs.value);
      if (hideExpired.value && cd.tier === "expired") return false;

      if (activeQuickFilter.value === "sprint" && cd.tier !== "sprint") return false;
      if (activeQuickFilter.value === "warn" && cd.tier !== "warn" && cd.tier !== "sprint") return false;
      if (activeQuickFilter.value === "90d" && (cd.daysLeft === null || cd.daysLeft <= 0 || cd.daysLeft > 90))
        return false;
      if (activeQuickFilter.value === "subscribed" && !isVenueSubscribed(v)) return false;
      if (activeQuickFilter.value === "custom" && !v.is_custom) return false;

      if (activeSubField.value !== "all" && !v.sub_fields.includes(activeSubField.value)) return false;
      if (activeRank.value !== "all" && v.rank?.ccf !== activeRank.value) return false;

      if (q) {
        const hay = `${v.name} ${v.full_name} ${v.track} ${v.place} ${v.comment} ${v.sub_fields.join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    })
    .sort((a, b) => {
      const ca = computeCountdown(a, nowMs.value);
      const cb = computeCountdown(b, nowMs.value);
      const order: Record<string, number> = {
        sprint: 0,
        warn: 1,
        normal: 2,
        tbd: 3,
        rolling: 4,
        expired: 5,
      };
      if (order[ca.tier] !== order[cb.tier]) return order[ca.tier] - order[cb.tier];
      if (ca.daysLeft !== null && cb.daysLeft !== null) return ca.daysLeft - cb.daysLeft;
      return a.name.localeCompare(b.name);
    });
});

async function handleToggleSubscribe(v: VenueItem) {
  const next = !isVenueSubscribed(v);
  subscriptionOverrides.value = { ...subscriptionOverrides.value, [v.id]: next };
  const res = await saveSubscriptions({ subscriptions: { [v.id]: next } });
  if (!res.ok) {
    showToast(res.error || "保存提醒开关失败（已暂存本地）", true);
  } else {
    showToast(next ? `已开启 ${v.name} 截稿提醒` : `已关闭 ${v.name} 截稿提醒`);
  }
}

async function handleUpdatePolicy(nextPolicy: ReminderPolicy) {
  reminderPolicy.value = nextPolicy;
  const res = await saveSubscriptions({ policy: nextPolicy });
  if (!res.ok) showToast(res.error || "更新提醒策略失败", true);
  else showToast("提醒策略已同步至云端");
}

function openAddModal() {
  editingVenue.value = null;
  modalOpen.value = true;
}

function openEditModal(v: VenueItem) {
  editingVenue.value = v;
  modalOpen.value = true;
}

async function handleSaveCustom(form: CustomVenueForm) {
  savingCustom.value = true;
  try {
    const res = await saveCustomVenue(form);
    if (!res.ok) {
      showToast(res.error || "保存自定义网址失败", true);
      return;
    }
    modalOpen.value = false;
    showToast(form.id ? `已更新「${form.name}」` : `已添加「${form.name}」，将自动纳入截稿追踪与提醒！`);
    await loadAllData();
  } finally {
    savingCustom.value = false;
  }
}

async function handleDeleteCustom(v: VenueItem) {
  if (!window.confirm(`确定要删除自定义追踪项「${v.name}」吗？`)) return;
  const res = await deleteCustomVenue(v.id);
  if (!res.ok) {
    showToast(res.error || "删除失败", true);
    return;
  }
  showToast(`已删除「${v.name}」`);
  await loadAllData();
}

async function handleInstallPwa() {
  if (!deferredInstallPrompt.value) return;
  deferredInstallPrompt.value.prompt();
  await deferredInstallPrompt.value.userChoice;
  deferredInstallPrompt.value = null;
}

onMounted(() => {
  loadAllData();
  timerHandle = window.setInterval(() => {
    nowMs.value = Date.now();
  }, 1000);
  window.addEventListener("beforeinstallprompt", (e: Event) => {
    e.preventDefault();
    deferredInstallPrompt.value = e;
  });
});

onUnmounted(() => {
  if (timerHandle !== null) clearInterval(timerHandle);
});
</script>

<template>
  <div class="min-h-screen pb-20 sm:pb-12">
    <HeaderBar
      :now-bjt-text="nowBjtText"
      :last-sync-bjt="lastSyncBjt"
      :loading="loading"
      :can-install-pwa="Boolean(deferredInstallPrompt)"
      @add-custom="openAddModal"
      @open-settings="settingsOpen = true"
      @refresh="loadAllData"
      @install-pwa="handleInstallPwa"
    />

    <main class="mx-auto max-w-7xl space-y-5 px-4 pt-5 sm:px-6">
      <!-- Urgency KPI Cards -->
      <StatsStrip
        :sprint-count="stats.sprint"
        :warn-count="stats.warn"
        :upcoming90-count="stats.upcoming90"
        :subscribed-count="stats.subscribed"
        :custom-count="stats.custom"
        :active-quick-filter="activeQuickFilter"
        @select-quick="activeQuickFilter = $event"
      />

      <!-- Category Tabs + Search + Filters -->
      <section class="space-y-3 rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm sm:p-4">
        <!-- Category Tabs -->
        <div class="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-1">
          <button
            v-for="tab in CATEGORY_TABS"
            :key="tab.key"
            type="button"
            class="shrink-0 rounded-xl px-3.5 py-1.5 text-xs font-semibold transition sm:text-sm"
            :class="
              activeCategory === tab.key
                ? 'bg-slate-900 text-white shadow-sm'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            "
            @click="activeCategory = tab.key"
          >
            {{ tab.label }}
          </button>
        </div>

        <!-- Search + View Switch + Secondary Filters -->
        <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div class="relative flex-1">
            <Search class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              v-model="searchQuery"
              type="search"
              placeholder="搜索会议、期刊、专刊主题（如 ISSTA、ICST、TSE、软件学报、MTSC、LLM...）"
              class="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <div class="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 p-1 text-xs">
              <SlidersHorizontal class="ml-1.5 h-3.5 w-3.5 text-slate-400" />
              <select
                v-model="activeSubField"
                class="bg-transparent px-1.5 py-1 font-medium text-slate-700 focus:outline-none"
              >
                <option value="all">全部方向</option>
                <option v-for="sf in SUB_FIELD_FILTERS.slice(1)" :key="sf" :value="sf">
                  {{ sf }}
                </option>
              </select>
              <span class="text-slate-300">|</span>
              <select
                v-model="activeRank"
                class="bg-transparent px-1.5 py-1 font-medium text-slate-700 focus:outline-none"
              >
                <option value="all">全部级别</option>
                <option v-for="rk in RANK_FILTERS.slice(1)" :key="rk" :value="rk">
                  CCF-{{ rk }}
                </option>
              </select>
            </div>

            <label class="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50">
              <input v-model="hideExpired" type="checkbox" class="rounded border-slate-300 text-indigo-600" />
              <span>隐藏已截稿</span>
            </label>

            <div class="inline-flex rounded-xl border border-slate-200 bg-slate-100 p-0.5">
              <button
                type="button"
                class="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold transition"
                :class="viewMode === 'cards' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500'"
                @click="viewMode = 'cards'"
              >
                <LayoutGrid class="h-3.5 w-3.5" />
                <span>看板</span>
              </button>
              <button
                type="button"
                class="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold transition"
                :class="viewMode === 'timeline' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-500'"
                @click="viewMode = 'timeline'"
              >
                <CalendarDays class="h-3.5 w-3.5" />
                <span>时间轴</span>
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- Results Count -->
      <div class="flex items-center justify-between text-xs text-slate-500">
        <span>
          当前展示 <strong class="font-mono text-slate-900">{{ filteredVenues.length }}</strong> 条记录
          <span v-if="activeQuickFilter !== 'all'" class="ml-1.5">
            ·
            <button type="button" class="text-indigo-600 underline" @click="activeQuickFilter = 'all'">
              清除快捷筛选
            </button>
          </span>
        </span>
        <span class="hidden sm:inline">所有时间均已换算为北京时间 (Asia/Shanghai, UTC+8)</span>
      </div>

      <!-- Cards View -->
      <section v-if="viewMode === 'cards'">
        <div
          v-if="!filteredVenues.length"
          class="rounded-2xl border border-dashed border-slate-300 bg-white p-12 text-center"
        >
          <p class="text-sm font-medium text-slate-600">当前筛选条件下没有找到匹配的会议或刊物</p>
          <button
            type="button"
            class="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
            @click="openAddModal"
          >
            <Plus class="h-4 w-4" />
            <span>手动添加您关心的会议/刊物网址</span>
          </button>
        </div>

        <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          <VenueCard
            v-for="v in filteredVenues"
            :key="v.id"
            :venue="v"
            :now-ms="nowMs"
            :subscribed="isVenueSubscribed(v)"
            @toggle-subscribe="handleToggleSubscribe"
            @edit-custom="openEditModal"
            @delete-custom="handleDeleteCustom"
          />
        </div>
      </section>

      <!-- Timeline View -->
      <TimelineView v-else :venues="filteredVenues" :now-ms="nowMs" />
    </main>

    <!-- Mobile Bottom Floating Action Bar -->
    <nav
      class="fixed bottom-0 left-0 right-0 z-30 flex items-center justify-around border-t border-slate-200 bg-white/95 px-4 py-2 backdrop-blur-md sm:hidden"
    >
      <button
        type="button"
        class="flex flex-col items-center gap-0.5 text-[11px] font-medium"
        :class="viewMode === 'cards' ? 'text-indigo-600' : 'text-slate-500'"
        @click="viewMode = 'cards'"
      >
        <LayoutGrid class="h-5 w-5" />
        <span>截稿看板</span>
      </button>
      <button
        type="button"
        class="-mt-5 flex h-12 w-12 items-center justify-center rounded-full bg-indigo-600 text-white shadow-lg shadow-indigo-500/30"
        @click="openAddModal"
      >
        <Plus class="h-6 w-6" />
      </button>
      <button
        type="button"
        class="flex flex-col items-center gap-0.5 text-[11px] font-medium"
        :class="viewMode === 'timeline' ? 'text-indigo-600' : 'text-slate-500'"
        @click="viewMode = 'timeline'"
      >
        <CalendarDays class="h-5 w-5" />
        <span>年度时间轴</span>
      </button>
    </nav>

    <!-- Modals & Drawers -->
    <CustomVenueModal
      :open="modalOpen"
      :editing-venue="editingVenue"
      :saving="savingCustom"
      @close="modalOpen = false"
      @submit="handleSaveCustom"
    />

    <SettingsDrawer
      :open="settingsOpen"
      :policy="reminderPolicy"
      :health="health"
      :kv-connected="kvConnected"
      @close="settingsOpen = false"
      @update-policy="handleUpdatePolicy"
    />

    <!-- Toast Notification -->
    <div
      v-if="toastText"
      class="fixed bottom-20 left-1/2 z-50 -translate-x-1/2 rounded-xl px-4 py-2.5 text-xs font-semibold text-white shadow-lg sm:bottom-6"
      :class="toastIsError ? 'bg-rose-600' : 'bg-slate-900'"
    >
      {{ toastText }}
    </div>
  </div>
</template>
