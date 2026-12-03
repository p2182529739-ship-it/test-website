/**
 * Toggle single-choice auto-submit and optional auto-next.
 */

<template>
  <el-dialog
    :model-value="modelValue"
    title="单选题自动作答"
    width="420px"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <p class="auto-answer-settings__copy">
      仅对单选题生效。关闭自动提交后，将不会自动跳到下一题。
    </p>
    <el-form label-position="top">
      <el-form-item label="自动提交">
        <el-switch
          :model-value="prefs.autoSubmit"
          active-text="选完即提交/保存"
          @update:model-value="setAutoSubmit"
        />
      </el-form-item>
      <el-form-item label="提交后自动下一题">
        <el-switch
          :model-value="prefs.autoNext"
          :disabled="!prefs.autoSubmit"
          active-text="提交后进入下一题"
          @update:model-value="setAutoNext"
        />
        <p v-if="!prefs.autoSubmit" class="auto-answer-settings__hint">
          需先开启「自动提交」
        </p>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button type="primary" @click="emit('update:modelValue', false)">完成</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { useAutoAnswerPrefs } from '@/composables/useAutoAnswerPrefs'

defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const { prefs, setAutoSubmit, setAutoNext } = useAutoAnswerPrefs()
</script>

<style scoped>
.auto-answer-settings__copy {
  margin: 0 0 16px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--ts-text-secondary);
}

.auto-answer-settings__hint {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--ts-text-muted);
}
</style>
