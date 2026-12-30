<script setup lang="ts">
import { reactive, ref, watch } from "vue";
import { Loader2, Sparkles, X } from "lucide-vue-next";
import type { CategoryType, CustomVenueForm, VenueItem } from "../types";
import { previewCustomUrl } from "../utils/api";
import { formatBjtDateTime } from "../utils/time";

const props = defineProps<{
  open: boolean;
  editingVenue: VenueItem | null;
  saving: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
  (e: "submit", form: CustomVenueForm): void;
}>();

const SUB_FIELD_OPTIONS = ["软件工程", "软件测试", "程序分析与验证", "AI4SE", "工程实践"];

const form = reactive<CustomVenueForm>({
  id: undefined,
  name: "",
  full_name: "",
  url: "",
  category: "intl_conf",
  sub_fields: ["软件工程", "软件测试"],
  rank_label: "",
  track: "Research Track",
  abstract_deadline_bjt: "",
  full_deadline_bjt: "",
  is_rolling: false,
  conference_date: "",
  place: "",
  comment: "",
  auto_parse: true,
  subscribed: true,
});

const previewLoading = ref(false);
const previewMessage = ref("");
const previewSuccess = ref(false);

function resetForm(v: VenueItem | null) {
  previewMessage.value = "";
  previewSuccess.value = false;
  if (!v) {
    form.id = undefined;
    form.name = "";
    form.full_name = "";
    form.url = "";
    form.category = "intl_conf";
    form.sub_fields = ["软件测试"];
    form.rank_label = "";
    form.track = "Research Track";
    form.abstract_deadline_bjt = "";
    form.full_deadline_bjt = "";
    form.is_rolling = false;
    form.conference_date = "";
    form.place = "";
    form.comment = "";
    form.auto_parse = true;
    form.subscribed = true;
    return;
  }
  form.id = v.id;
  form.name = v.name;
  form.full_name = v.full_name;
  form.url = v.url;
  form.category = v.category;
  form.sub_fields = [...v.sub_fields];
  form.rank_label = v.rank?.label || "";
  form.track = v.track;
  form.abstract_deadline_bjt = v.abstract_deadline_bjt ? formatBjtDateTime(v.abstract_deadline_bjt) : "";
  form.full_deadline_bjt = v.full_deadline_bjt ? formatBjtDateTime(v.full_deadline_bjt) : "";
  form.is_rolling = v.is_rolling;
  form.conference_date = v.conference_date;
  form.place = v.place;
  form.comment = v.comment;
  form.auto_parse = true;
  form.subscribed = true;
}

watch(
  () => [props.open, props.editingVenue] as const,
  ([isOpen, venue]) => {
    if (isOpen) resetForm(venue);
  },
  { immediate: true }
);

function toggleSubField(sf: string) {
  const idx = form.sub_fields.indexOf(sf);
  if (idx >= 0) form.sub_fields.splice(idx, 1);
  else form.sub_fields.push(sf);
}

async function handleAutoPreview() {
  if (!form.url.trim()) {
    previewMessage.value = "请先填写会议或期刊专刊的官方网址（以 http:// 或 https:// 开头）";
    previewSuccess.value = false;
    return;
  }
  previewLoading.value = true;
  previewMessage.value = "";
  try {
    const res = await previewCustomUrl(form.url.trim());
    if (res.page_title && !form.name.trim()) {
      form.name = res.page_title.slice(0, 48);
    }
    if (res.page_title && !form.full_name.trim()) {
      form.full_name = res.page_title;
    }
    if (res.abstract_deadline_bjt) {
      form.abstract_deadline_bjt = res.abstract_deadline_bjt;
    }
    if (res.full_deadline_bjt) {
      form.full_deadline_bjt = res.full_deadline_bjt;
    }
    previewSuccess.value = Boolean(res.abstract_deadline_bjt || res.full_deadline_bjt);
    previewMessage.value = res.note;
  } finally {
    previewLoading.value = false;
  }
}

function handleSubmit() {
  if (!form.name.trim() || !form.url.trim()) return;
  emit("submit", { ...form, sub_fields: [...form.sub_fields] });
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/60 p-0 backdrop-blur-xs sm:items-center sm:p-4"
    @click.self="$emit('close')"
  >
    <div class="max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl">
      <div class="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-white px-5 py-4">
        <div>
          <h2 class="text-base font-bold text-slate-900">
            {{ editingVenue ? "编辑自定义会议 / 刊物" : "添加自定义关注的会议 / 刊物" }}
          </h2>
          <p class="text-xs text-slate-500">填好官方网址，系统将自动解析并纳入北京时间提前提醒</p>
        </div>
        <button
          type="button"
          class="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          @click="$emit('close')"
        >
          <X class="h-5 w-5" />
        </button>
      </div>

      <form class="space-y-4 p-5" @submit.prevent="handleSubmit">
        <!-- URL + Smart Preview -->
        <div>
          <label class="block text-xs font-semibold text-slate-700">
            官方投稿 / 专刊网址 (URL) <span class="text-rose-500">*</span>
          </label>
          <div class="mt-1.5 flex flex-col gap-2 sm:flex-row">
            <input
              v-model="form.url"
              type="url"
              required
              placeholder="https://conf.researchr.org/home/... 或期刊专刊链接"
              class="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
            <button
              type="button"
              :disabled="previewLoading"
              class="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-indigo-50 px-3.5 py-2 text-xs font-semibold text-indigo-700 ring-1 ring-indigo-200 transition hover:bg-indigo-100 disabled:opacity-60"
              @click="handleAutoPreview"
            >
              <Loader2 v-if="previewLoading" class="h-3.5 w-3.5 animate-spin" />
              <Sparkles v-else class="h-3.5 w-3.5" />
              <span>自动识别截稿日</span>
            </button>
          </div>
          <p
            v-if="previewMessage"
            class="mt-1.5 rounded-lg px-2.5 py-1.5 text-xs"
            :class="previewSuccess ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'"
          >
            {{ previewMessage }}
          </p>
        </div>

        <!-- Name & Category -->
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label class="block text-xs font-semibold text-slate-700">
              简称 / 名称 <span class="text-rose-500">*</span>
            </label>
            <input
              v-model="form.name"
              type="text"
              required
              placeholder="例如：Fuzzing 2027 / TOSEM 大模型专刊"
              class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label class="block text-xs font-semibold text-slate-700">所属分类</label>
            <select
              v-model="form.category"
              class="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            >
              <option value="intl_conf">国际学术会议</option>
              <option value="intl_journal_si">国际期刊专刊 / Journal-First</option>
              <option value="domestic_cn">国内会议与中文期刊专刊</option>
              <option value="industry_testing">软件测试行业大会</option>
              <option value="intl_journal_rolling">常年征稿期刊（无截稿日）</option>
            </select>
          </div>
        </div>

        <!-- Deadlines in Beijing Time (optional manual override) -->
        <div v-if="form.category !== 'intl_journal_rolling'" class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label class="block text-xs font-semibold text-slate-700">
              摘要截稿时间（北京时间，选填）
            </label>
            <input
              v-model="form.abstract_deadline_bjt"
              type="text"
              placeholder="如 2027-05-10 19:59（留空则自动解析）"
              class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700">
              全文截稿时间（北京时间，选填）
            </label>
            <input
              v-model="form.full_deadline_bjt"
              type="text"
              placeholder="如 2027-05-17 19:59（留空则自动解析）"
              class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <!-- Rank label & Track -->
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label class="block text-xs font-semibold text-slate-700">级别/标签（选填）</label>
            <input
              v-model="form.rank_label"
              type="text"
              placeholder="例如：CCF-B / 导师推荐 / 重点专刊"
              class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-slate-700">轨道 / 专题（选填）</label>
            <input
              v-model="form.track"
              type="text"
              placeholder="Research Track / Special Issue"
              class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <!-- Sub-fields -->
        <div>
          <label class="block text-xs font-semibold text-slate-700">研究方向标签</label>
          <div class="mt-1.5 flex flex-wrap gap-1.5">
            <button
              v-for="sf in SUB_FIELD_OPTIONS"
              :key="sf"
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition"
              :class="
                form.sub_fields.includes(sf)
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              "
              @click="toggleSubField(sf)"
            >
              {{ sf }}
            </button>
          </div>
        </div>

        <!-- Notes & toggles -->
        <div>
          <label class="block text-xs font-semibold text-slate-700">备注（选填）</label>
          <input
            v-model="form.comment"
            type="text"
            placeholder="例如：页数限制 10 页 / 双盲评审"
            class="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div class="flex flex-wrap items-center gap-4 rounded-xl bg-slate-50 px-3.5 py-2.5 text-xs text-slate-700">
          <label class="inline-flex cursor-pointer items-center gap-2">
            <input v-model="form.auto_parse" type="checkbox" class="rounded border-slate-300 text-indigo-600" />
            <span>允许云端定时自动监测该网址延期/更新</span>
          </label>
          <label class="inline-flex cursor-pointer items-center gap-2">
            <input v-model="form.subscribed" type="checkbox" class="rounded border-slate-300 text-indigo-600" />
            <span>自动开启 30天/7天/延期推送提醒</span>
          </label>
        </div>

        <div class="flex items-center justify-end gap-2 border-t border-slate-100 pt-3">
          <button
            type="button"
            class="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
            @click="$emit('close')"
          >
            取消
          </button>
          <button
            type="submit"
            :disabled="saving"
            class="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-500 disabled:opacity-60"
          >
            <Loader2 v-if="saving" class="h-4 w-4 animate-spin" />
            <span>{{ editingVenue ? "保存修改" : "确认添加" }}</span>
          </button>
        </div>
      </form>
    </div>
  </div>
</template>
