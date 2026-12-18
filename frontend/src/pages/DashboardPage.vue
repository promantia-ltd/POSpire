<template>
  <div class="dashboard-skin">
    <Dashboard />
  </div>
</template>

<script>
import Dashboard from "@/components/dashboard/Dashboard.vue";

export default {
  name: "DashboardPage",
  components: {
    Dashboard,
  },
};
</script>

<style scoped>
/* Presentation-only skin for the dashboard (POSpire UI redesign, page 4).
   Uses the --pos-* tokens; child widgets are reached with :deep(). */
.dashboard-skin :deep(.dashboard-page) {
  padding: 20px 24px 32px;
}

/* Cards: neutral border, 12px radius, soft shadow */
.dashboard-skin :deep(.v-card.number-card),
.dashboard-skin :deep(.v-card.widget-grid__card) {
  border: 1px solid var(--pos-border, var(--pospire-border));
  border-radius: var(--pos-radius-lg, 12px);
  box-shadow: var(--pos-shadow-sm, 0 1px 2px rgba(16, 24, 40, 0.06));
}

/* KPI cards: small grey label, large bold value, icon tile in teal tint */
.dashboard-skin :deep(.number-card__title) {
  font-size: 13px;
  font-weight: 500;
}
.dashboard-skin :deep(.number-card__value) {
  font-size: 24px;
  font-weight: 700;
}
.dashboard-skin :deep(.number-card__icon) {
  border-radius: 8px;
}

/* Six KPI cards in one row on wide screens; 3 per row below 1280px */
@media (max-width: 1279px) {
  .dashboard-skin :deep(.widget-grid > .v-col-md-2) {
    flex: 0 0 33.3333%;
    max-width: 33.3333%;
  }
}

/* Widget titles */
.dashboard-skin :deep(.widget-grid__title) {
  font-size: 15px;
  font-weight: 700;
}

/* Tables: small uppercase header, hairline row dividers, teal-tint hover */
.dashboard-skin :deep(table thead th) {
  font-size: 11px !important;
  font-weight: 600 !important;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--pos-text-muted, var(--pospire-text-muted)) !important;
}
.dashboard-skin :deep(table tbody tr) {
  transition: background-color 0.15s ease;
}
@media (hover: hover) and (pointer: fine) {
  .dashboard-skin :deep(table tbody tr:hover) {
    background: var(--pos-primary-tint, rgba(0, 175, 193, 0.08));
  }
}
</style>
