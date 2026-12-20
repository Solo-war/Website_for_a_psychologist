<script setup>
import { watch } from 'vue'

const props = defineProps({
  offset: { type: Number, required: true },
  limit: { type: Number, required: true },
  total: { type: Number, required: true },
  disabled: { type: Boolean, default: false },
})

const emit = defineEmits(['change'])

watch(
  () => [props.total, props.offset, props.limit, props.disabled],
  ([total, offset, limit, disabled]) => {
    if (!disabled && limit > 0 && offset > 0 && offset >= total) {
      const lastOffset = Math.max(0, Math.floor((total - 1) / limit) * limit)
      emit('change', lastOffset)
    }
  },
  { immediate: true },
)
</script>

<template>
  <div v-if="total > limit" class="pagination-row">
    <span class="pagination-info tabular-nums">
      Показано {{ offset + 1 }}–{{ Math.min(offset + limit, total) }} из {{ total }}
    </span>
    <div class="pagination-buttons">
      <button
        type="button"
        class="btn btn-secondary btn-sm"
        data-testid="pagination-prev"
        :disabled="offset === 0 || disabled"
        @click="emit('change', Math.max(0, offset - limit))"
      >
        Назад
      </button>
      <button
        type="button"
        class="btn btn-secondary btn-sm"
        data-testid="pagination-next"
        :disabled="offset + limit >= total || disabled"
        @click="emit('change', offset + limit)"
      >
        Вперёд
      </button>
    </div>
  </div>
</template>

<style scoped>
.pagination-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.pagination-info {
  font-size: 0.85rem;
  color: var(--text-secondary);
}

.pagination-buttons {
  display: flex;
  gap: 0.5rem;
}
</style>
