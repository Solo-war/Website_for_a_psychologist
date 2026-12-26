<script setup>
const emit = defineEmits(['go-to-test'])
</script>

<template>
  <section class="card help-card" data-testid="help-view">
    <div class="help-header">
      <div>
        <span class="badge badge-neutral">Методика Шульте · Стандарт 5 × 5</span>
        <h2 class="help-heading">Справка по тесту и расчёту показателей</h2>
        <p class="help-subtitle">
          Как проходит тестирование, откуда берутся значения и как их правильно читать.
        </p>
      </div>
      <button
        type="button"
        class="btn btn-primary"
        data-testid="help-go-to-test-btn"
        @click="emit('go-to-test')"
      >
        Перейти к тестированию
      </button>
    </div>

    <!-- 1. О методике -->
    <section class="help-section">
      <h3 class="help-section-title">1. О методике «Таблицы Шульте»</h3>
      <p>
        Методика предназначена для оценки темпа сенсомоторной реакции, устойчивости и
        распределения внимания. Стандартная серия состоит из <strong>5 таблиц размером 5 × 5</strong>,
        в каждой из которых в случайном порядке расположены числа от <strong>1 до 25</strong>.
      </p>
    </section>

    <!-- 2. Правила и измерение -->
    <section class="help-section">
      <h3 class="help-section-title">2. Как проходит измерение и правила</h3>
      <ul class="help-list">
        <li>
          <strong>Выполнение таблиц:</strong> в каждой таблице необходимо последовательно нажимать
          числа от <strong>1</strong> до <strong>25</strong> по возрастанию.
        </li>
        <li>
          <strong>Измерение времени:</strong> время фиксируется отдельно для каждой таблицы
          (<code>T₁…T₅</code>) в миллисекундах и отображается на экране в секундах.
        </li>
        <li>
          <strong>Ошибки:</strong> ошибочное нажатие увеличивает счётчик ошибок текущей таблицы
          на 1. Таймер при этом не останавливается, и система продолжает ждать то же целевое число.
        </li>
        <li>
          <strong>Прерывание:</strong> остановить тест можно только после показа очередной таблицы
          <strong>до первого нажатия на любое число</strong> в ней. После первого нажатия кнопка
          прерывания блокируется до следующей таблицы.
        </li>
        <li>
          <strong>Сохранение и история:</strong> после завершения 5-й таблицы результат сразу
          виден на экране, но попадает в «Историю тестирований» только после нажатия кнопки
          <strong>«Сохранить»</strong>.
        </li>
        <li>
          <strong>Сравнение и отчёты:</strong> в разделе «История тестирований» можно открыть
          любой сохранённый протокол, выгрузить его в PDF и сравнить два выбранных протокола.
        </li>
      </ul>
    </section>

    <!-- 3. Формулы -->
    <section class="help-section" data-testid="help-formulas">
      <h3 class="help-section-title">3. Формулы расчёта показателей</h3>
      <div class="formula-grid">
        <div class="formula-box">
          <div class="formula-label">Общее время и ошибки</div>
          <code class="formula-expr">T<sub>итого</sub> = T₁ + T₂ + T₃ + T₄ + T₅</code>
          <p class="formula-note">Суммарное время прохождения всех завершённых таблиц и сумма ошибок.</p>
        </div>

        <div class="formula-box">
          <div class="formula-label">ЭР — Эффективность работы</div>
          <code class="formula-expr">ЭР = (T₁ + T₂ + T₃ + T₄ + T₅) / 5</code>
          <p class="formula-note">Среднее время прохождения одной таблицы (в секундах, округление до 2 знаков).</p>
        </div>

        <div class="formula-box">
          <div class="formula-label">ВР — Врабатываемость</div>
          <code class="formula-expr">ВР = T₁ / ЭР<sub>raw</sub></code>
          <p class="formula-note">
            Отношение времени 1-й таблицы к среднему времени. В расчёте используется
            <strong>неокруглённое</strong> значение <code>ЭР<sub>raw</sub></code>.
          </p>
        </div>

        <div class="formula-box">
          <div class="formula-label">ПУ — Психическая устойчивость</div>
          <code class="formula-expr">ПУ = T₄ / ЭР<sub>raw</sub></code>
          <p class="formula-note">
            Отношение времени 4-й таблицы к <strong>неокруглённому</strong>
            <code>ЭР<sub>raw</sub></code>.
          </p>
        </div>
      </div>
      <p class="help-note">
        Если сеанс был прерван (завершено меньше 5 таблиц) или общее время равно 0, индексы
        <strong>ЭР, ВР и ПУ</strong> не рассчитываются и помечаются как недоступные.
      </p>
    </section>

    <!-- 4. Пример расчёта -->
    <section class="help-section" data-testid="help-example">
      <h3 class="help-section-title">4. Пример расчёта</h3>
      <div class="example-box">
        <p class="example-line tabular-nums">
          Пусть время таблиц составило:
          <strong>T₁ = 24.35 с</strong>, <strong>T₂ = 22.10 с</strong>,
          <strong>T₃ = 25.80 с</strong>, <strong>T₄ = 23.40 с</strong>,
          <strong>T₅ = 21.95 с</strong>; ошибок всего: <strong>4</strong>.
        </p>
        <ul class="help-list tabular-nums">
          <li><strong>Общее время:</strong> 24.35 + 22.10 + 25.80 + 23.40 + 21.95 = <strong>117.60 с</strong></li>
          <li><strong>ЭР:</strong> 117.60 / 5 = <strong>23.52 с</strong></li>
          <li><strong>ВР:</strong> 24.35 / 23.52 ≈ <strong>1.04</strong></li>
          <li><strong>ПУ:</strong> 23.40 / 23.52 ≈ <strong>0.99</strong></li>
        </ul>
      </div>
    </section>

    <!-- 5. Интерпретация -->
    <section class="help-section" data-testid="help-interpretation">
      <h3 class="help-section-title">5. Как читать значения</h3>
      <div class="table-wrap">
        <table class="help-table">
          <thead>
            <tr>
              <th>Показатель</th>
              <th>Ориентир</th>
              <th>Что означает</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>ЭР</strong></td>
              <td>Чем меньше, тем выше темп</td>
              <td>Средняя скорость поиска чисел от 1 до 25 по всей серии.</td>
            </tr>
            <tr>
              <td><strong>ВР</strong></td>
              <td>Норма &lt; 1,00 / ≥ 1,00</td>
              <td>
                <strong>&lt; 1,00</strong> — быстрое включение в работу;
                <strong>≥ 1,00</strong> — требуется больше времени на подготовку в начале теста.
              </td>
            </tr>
            <tr>
              <td><strong>ПУ</strong></td>
              <td>Норма &lt; 1,00 / ≥ 1,00</td>
              <td>
                <strong>&lt; 1,00</strong> — хорошая устойчивость и выносливость;
                <strong>≥ 1,00</strong> — возможна утомляемость и снижение концентрации к концу серии.
              </td>
            </tr>
            <tr>
              <td><strong>Сравнение протоколов</strong></td>
              <td>Подсветка лучшего значения</td>
              <td>
                В «Истории тестирований» протоколы A (ранний) и B (поздний) сравниваются в общей
                таблице; меньшие значения времени, ошибок, ЭР, ВР и ПУ выделяются зелёным.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 6. Предупреждение -->
    <div class="alert alert-warning" role="note" data-testid="help-disclaimer">
      <span>
        <strong>Важно:</strong> результаты тестирования и рассчитанные индексы носят справочный
        характер. Автоматический расчёт <strong>не является медицинским диагнозом</strong> —
        итоговую интерпретацию выполняет психолог с учётом условий прохождения и динамики.
      </span>
    </div>
  </section>
</template>

<style scoped>
.help-card {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}

.help-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.help-heading {
  margin: 0.5rem 0 0.25rem;
  font-size: 1.4rem;
  font-weight: 700;
}

.help-subtitle {
  margin: 0;
  color: var(--text-muted);
  font-size: 0.95rem;
}

.help-section {
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.help-section p {
  margin: 0;
  line-height: 1.55;
}

.help-section-title {
  margin: 0;
  font-size: 1.08rem;
  font-weight: 700;
}

.help-list {
  margin: 0;
  padding-left: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  line-height: 1.5;
}

.formula-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.85rem;
}

.formula-box,
.example-box {
  padding: 0.85rem 1rem;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background-color: var(--bg-subtle);
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.formula-label {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--text-muted);
}

.formula-expr {
  font-size: 0.98rem;
  font-weight: 700;
}

.formula-note,
.help-note {
  font-size: 0.86rem;
  color: var(--text-muted);
  line-height: 1.45;
}

.example-line {
  line-height: 1.5;
}

.table-wrap {
  overflow-x: auto;
}

.help-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.92rem;
}

.help-table th,
.help-table td {
  padding: 0.6rem 0.75rem;
  border-bottom: 1px solid var(--border-subtle);
  text-align: left;
  vertical-align: top;
}

.help-table th {
  font-weight: 600;
  color: var(--text-muted);
}
</style>
