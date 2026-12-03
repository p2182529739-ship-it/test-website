/**
 * TsField — floating-label field wrapper.
 *
 * Label sits inside the control when empty, floats above the border when the
 * field is focused or has content, and stays visible in both states. Never
 * placeholder-only: the label is always rendered.
 *
 * Usage: wrap an input/select/textarea/number control inside TsField and
 * pass `filled` when the control has a value. Focus is detected with
 * `:focus-within`, so no focus props are needed.
 */
<template>
  <div
    class="ts-field"
    :class="[{ 'is-float': filled }, `ts-field--${layout}`]"
  >
    <div class="ts-field__control">
      <label class="ts-field__label">
        {{ label }}<span v-if="required" class="ts-field__asterisk">*</span>
      </label>
      <slot />
    </div>
    <p v-if="hint" class="ts-field__hint">{{ hint }}</p>
  </div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  /** Visible label — always rendered. */
  label: string
  /** True when the wrapped control has a value. Parent owns this check. */
  filled?: boolean
  /** Shows a required marker next to the label. */
  required?: boolean
  /** Quiet helper text rendered under the control. */
  hint?: string
  /** Selects a label-above layout for dense editor forms. */
  layout?: 'floating' | 'stacked'
}>(), {
  layout: 'floating',
})
</script>

<style scoped lang="scss">
.ts-field {
  display: block;
  width: 100%;

  :deep(.el-input__wrapper),
  :deep(.el-textarea__inner),
  :deep(.el-select__wrapper) {
    background: #fff;
  }
}

/* Label is positioned against the control only, never against hint/error. */
.ts-field__control {
  position: relative;
  display: block;
  width: 100%;

  :deep(.el-input),
  :deep(.el-select),
  :deep(.el-input-number),
  :deep(.el-textarea) {
    width: 100%;
  }

  :deep(.el-input__wrapper),
  :deep(.el-select__wrapper) {
    align-items: center;
    min-height: 44px;
    box-sizing: border-box;
  }

  :deep(.el-input__inner) {
    height: auto;
    line-height: 22px;
  }

  :deep(.el-select__selection),
  :deep(.el-select__placeholder),
  :deep(.el-select__selected-item) {
    display: flex;
    align-items: center;
  }

  /* TsField owns the empty-state label; hide native placeholders. */
  :deep(.el-select__placeholder) {
    opacity: 0;
  }

  :deep(.el-input__inner::placeholder) {
    color: transparent;
  }
}

.ts-field__label {
  position: absolute;
  z-index: 2;
  left: 12px;
  top: 50%;
  transform: translateY(-50%);
  max-width: calc(100% - 24px);
  padding: 0 4px;
  overflow: hidden;
  font-size: 14px;
  line-height: 20px;
  color: var(--ts-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
  background: transparent;
  pointer-events: none;
  transition:
    top 160ms cubic-bezier(0.22, 1, 0.36, 1),
    transform 160ms cubic-bezier(0.22, 1, 0.36, 1),
    font-size 160ms cubic-bezier(0.22, 1, 0.36, 1),
    color 140ms ease,
    background-color 140ms ease;
}

.ts-field__control:has(.el-input__prefix) .ts-field__label {
  left: 40px;
}

.ts-field:has(.el-input__prefix):focus-within .ts-field__label,
.ts-field:has(.el-input__prefix).is-float .ts-field__label {
  left: 12px;
}

.ts-field:focus-within .ts-field__label,
.ts-field.is-float .ts-field__label {
  top: 0;
  transform: translateY(-50%);
  font-size: 12px;
  line-height: 16px;
  color: var(--ts-text-regular);
  background: #fff;
  border-radius: 2px;
}

.ts-field:focus-within .ts-field__label {
  color: var(--ts-accent);
}

.ts-field.is-float .ts-field__control :deep(.el-select__placeholder),
.ts-field:focus-within .ts-field__control :deep(.el-select__placeholder) {
  opacity: 1;
}

.ts-field__asterisk {
  margin-left: 2px;
  color: var(--el-color-danger);
}

.ts-field__hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ts-text-muted);
}

.ts-field.is-error .ts-field__label,
.ts-field.is-error:focus-within .ts-field__label {
  color: var(--el-color-danger);
}

.ts-field--stacked {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 8px;

  .ts-field__control {
    position: static;
  }

  .ts-field__label {
    position: static;
    z-index: auto;
    max-width: 100%;
    padding: 0;
    overflow-wrap: anywhere;
    transform: none;
    font-size: 13px;
    line-height: 18px;
    color: var(--ts-text-secondary);
    text-overflow: clip;
    white-space: normal;
    background: transparent;
  }

  &:focus-within .ts-field__label {
    color: var(--ts-accent);
  }

  .ts-field__control :deep(.el-select__placeholder),
  .ts-field__control :deep(.el-input__inner::placeholder) {
    opacity: 1;
    color: var(--el-text-color-placeholder);
  }

  .ts-field__hint {
    margin-top: 0;
  }
}

.ts-field--stacked.is-error .ts-field__label,
.ts-field--stacked.is-error:focus-within .ts-field__label {
  color: var(--el-color-danger);
}
</style>
