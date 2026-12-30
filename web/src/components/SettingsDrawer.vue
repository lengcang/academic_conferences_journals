<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { Check, Copy, KeyRound, Loader2, Send, ShieldCheck, X } from "lucide-vue-next";
import type { HealthResponse, ReminderPolicy } from "../types";
import {
  getSavedPasscode,
  setSavedPasscode,
  triggerTestNotification,
} from "../utils/api";
import { formatBjtDateTime } from "../utils/time";

const props = defineProps<{
  open: boolean;
  policy: ReminderPolicy;
  health: HealthResponse;
  kvConnected: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "update-policy", policy: ReminderPolicy): void;
}>();

const passcode = ref(getSavedPasscode());
const passcodeSaved = ref(false);
const testLoading = ref(false);
const testResult = ref<{ ok: boolean; message: string } | null>(null);
const copiedIcs = ref(false);

const localPolicy = ref<ReminderPolicy>({ ...props.policy });

watch(
  () => props.policy,
  (val) => {
    localPolicy.value = { ...val };
  },
  { deep: true }
);

const icsFeedUrl = computed(() => `${window.location.origin}/api/ics`);

function savePasscode() {
  setSavedPasscode(passcode.value);
  passcodeSaved.value = true;
  setTimeout(() => (passcodeSaved.value = false), 2000);
}

function toggleRule(key: keyof ReminderPolicy) {
  localPolicy.value[key] = !localPolicy.value[key];
  emit("update-policy", { ...localPolicy.value });
}

async function handleTestPush() {
  testLoading.value = true;
  testResult.value = null;
  try {
    testResult.value = await triggerTestNotification();
  } finally {
    testLoading.value = false;
  }
}

async function copyIcsUrl() {
  try {
    await navigator.clipboard.writeText(icsFeedUrl.value);
    copiedIcs.value = true;
    setTimeout(() => (copiedIcs.value = false), 2000);
  } catch {
    // ignore
  }
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-xs"
    @click.self="$emit('close')"
  >
    <div class="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-slate-100 px-5 py-4">
        <div>
          <h2 class="text-base font-bold text-slate-900">推送提醒与系统状态</h2>
          <p class="text-xs text-slate-500">管理 4 节点提醒规则、测试微信弹窗与日历订阅</p>
        </div>
        <button
          type="button"
          class="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          @click="$emit('close')"
        >
          <X class="h-5 w-5" />
        </button>
      </div>

      <div class="flex-1 space-y-6 overflow-y-auto p-5">
        <!-- 1. 4-Node Reminder Switches -->
        <section>
          <h3 class="text-xs font-bold uppercase tracking-wider text-slate-500">
            四节点北京时间提醒策略
          </h3>
          <div class="mt-2.5 space-y-2">
            <label
              class="flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5 hover:bg-slate-50"
            >
              <div>
                <div class="text-sm font-semibold text-slate-800">摘要截稿前 30 天提醒</div>
                <div class="text-xs text-slate-500">提前一个月提醒提交 Abstract，防漏投</div>
              </div>
              <input
                type="checkbox"
                :checked="localPolicy.remind_abstract_30d"
                class="h-4 w-4 rounded border-slate-300 text-indigo-600"
                @change="toggleRule('remind_abstract_30d')"
              />
            </label>

            <label
              class="flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5 hover:bg-slate-50"
            >
              <div>
                <div class="text-sm font-semibold text-slate-800">全文截稿前 30 天提醒</div>
                <div class="text-xs text-slate-500">全文截稿前一个月准时推送（同日自动合并）</div>
              </div>
              <input
                type="checkbox"
                :checked="localPolicy.remind_full_30d"
                class="h-4 w-4 rounded border-slate-300 text-indigo-600"
                @change="toggleRule('remind_full_30d')"
              />
            </label>

            <label
              class="flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5 hover:bg-slate-50"
            >
              <div>
                <div class="text-sm font-semibold text-slate-800">截稿前 7 天最后冲刺提醒</div>
                <div class="text-xs text-slate-500">摘要与全文进入最后一周时发出紧急弹窗</div>
              </div>
              <input
                type="checkbox"
                :checked="localPolicy.remind_7d_sprint"
                class="h-4 w-4 rounded border-slate-300 text-indigo-600"
                @change="toggleRule('remind_7d_sprint')"
              />
            </label>

            <label
              class="flex cursor-pointer items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2.5 hover:bg-slate-50"
            >
              <div>
                <div class="text-sm font-semibold text-slate-800">截稿延期 / 时间变动即时提醒</div>
                <div class="text-xs text-slate-500">检测到官网延期或变更时立即推送新旧对比</div>
              </div>
              <input
                type="checkbox"
                :checked="localPolicy.remind_deadline_change"
                class="h-4 w-4 rounded border-slate-300 text-indigo-600"
                @change="toggleRule('remind_deadline_change')"
              />
            </label>
          </div>
        </section>

        <!-- 2. Team Passcode & Test Push -->
        <section class="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
          <div class="flex items-center gap-2 text-xs font-bold text-slate-700">
            <KeyRound class="h-4 w-4 text-indigo-600" />
            <span>团队写入口令（防止陌生人修改自定义网址）</span>
          </div>
          <div class="flex gap-2">
            <input
              v-model="passcode"
              type="password"
              placeholder="若部署时设置了 TEAM_PASSCODE 请填入"
              class="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs focus:border-indigo-500 focus:outline-none"
            />
            <button
              type="button"
              class="rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
              @click="savePasscode"
            >
              {{ passcodeSaved ? "已保存" : "保存" }}
            </button>
          </div>

          <div class="border-t border-slate-200 pt-3">
            <button
              type="button"
              :disabled="testLoading"
              class="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-60"
              @click="handleTestPush"
            >
              <Loader2 v-if="testLoading" class="h-4 w-4 animate-spin" />
              <Send v-else class="h-4 w-4" />
              <span>发送一条测试消息到我的微信 / 手机</span>
            </button>
            <p
              v-if="testResult"
              class="mt-2 rounded-lg px-2.5 py-1.5 text-xs"
              :class="testResult.ok ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'"
            >
              {{ testResult.message }}
            </p>
          </div>
        </section>

        <!-- 3. ICS Calendar Subscription -->
        <section>
          <h3 class="text-xs font-bold uppercase tracking-wider text-slate-500">
            系统日历订阅 (.ics 双保险)
          </h3>
          <p class="mt-1 text-xs text-slate-500">
            复制到 Windows 日历 / 安卓手机日历 / 飞书日历“通过 URL 订阅”，自带提前 30 天与 7 天本地提醒：
          </p>
          <div class="mt-2 flex gap-2">
            <input
              :value="icsFeedUrl"
              readonly
              class="flex-1 truncate rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 font-mono text-xs text-slate-600"
            />
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              @click="copyIcsUrl"
            >
              <Check v-if="copiedIcs" class="h-3.5 w-3.5 text-emerald-600" />
              <Copy v-else class="h-3.5 w-3.5" />
              <span>{{ copiedIcs ? "已复制" : "复制" }}</span>
            </button>
          </div>
        </section>

        <!-- 4. Source Health Monitors -->
        <section>
          <div class="flex items-center justify-between">
            <h3 class="text-xs font-bold uppercase tracking-wider text-slate-500">
              数据源同步健康状态
            </h3>
            <span
              class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
              :class="kvConnected ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'"
            >
              <ShieldCheck class="h-3 w-3" />
              {{ kvConnected ? "云端 KV 已连接" : "静态预览模式" }}
            </span>
          </div>

          <div class="mt-2.5 space-y-2">
            <div
              v-for="src in health.sources"
              :key="src.source"
              class="rounded-xl border border-slate-200 p-3 text-xs"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="font-semibold text-slate-800">{{ src.label }}</span>
                <span
                  class="rounded-full px-2 py-0.5 text-[10px] font-bold"
                  :class="
                    src.status === 'ok'
                      ? 'bg-emerald-100 text-emerald-700'
                      : src.status === 'warn'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-rose-100 text-rose-700'
                  "
                >
                  {{ src.status === "ok" ? `正常 (${src.count})` : src.status === "warn" ? `部分跳过 (${src.count})` : "异常" }}
                </span>
              </div>
              <p class="mt-1 text-[11px] text-slate-500">{{ src.message }}</p>
              <p v-if="src.last_run_bjt" class="mt-0.5 font-mono text-[10px] text-slate-400">
                更新时间：{{ formatBjtDateTime(src.last_run_bjt) }}
              </p>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
