<template>
	<div fluid class="payments-page">
		<v-row v-show="!dialog">
			<v-col md="8" cols="12" class="pb-2 pr-0">
				<v-card
					class="modern-payments-card mx-auto mt-3 overflow-y-auto"
					:style="{
					height:
						'calc(100dvh - var(--v-layout-top, 48px) - var(--pospire-banner-height, 0px) - 24px)',
					'max-height':
						'calc(100dvh - var(--v-layout-top, 48px) - var(--pospire-banner-height, 0px) - 24px)',
				}"
				>
					<!-- PaidInvoice dialog has no visible DOM footprint; placed outside layout divs -->
					<PaidInvoice></PaidInvoice>
					<div class="modern-payments-content">
						<!-- Customer Section -->
						<div class="mb-6 customer-section-wrapper">
							<Customer :show-actions="false"></Customer>
						</div>

						<!-- Invoices Section -->
						<div class="mb-6 invoices-section-wrapper">
							<div class="section-header mb-4">
								<v-card class="modern-section-card" variant="flat">
									<v-card-title class="section-title">
										<v-icon class="section-icon" size="24" color="primary"
											>mdi-file-document-outline</v-icon
										>
										<div class="section-text">
											<div class="section-main-title">
												{{ __("Invoices") }}
											</div>
											<div
												v-if="total_outstanding_amount"
												class="section-subtitle"
											>
												{{ __("Total Outstanding") }}:
												{{ currencySymbol(pos_profile.currency) }}
												{{ formatCurrency(total_outstanding_amount) }}
											</div>
										</div>
										<div v-if="total_selected_invoices" class="section-badge">
											<v-chip color="primary" variant="flat" size="small">
												{{ __("Selected") }}:
												{{ currencySymbol(pos_profile.currency) }}
												{{ formatCurrency(total_selected_invoices) }}
											</v-chip>
										</div>
									</v-card-title>
								</v-card>
							</div>
							<v-row :align="center" no-gutters class="mb-1">
								<v-col md="4" cols="12">
									<v-select
										density="compact"
										variant="outlined"
										hide-details
										clearable
										bg-color="surface"
										v-model="pos_profile_search"
										:items="pos_profiles_list"
										item-value="name"
										label="Select POS Profile"
									></v-select>
								</v-col>
								<v-col> </v-col>
								<v-col md="4" cols="6">
									<v-switch
										v-model="include_paid"
										color="primary"
										inset
										dense
										hide-details
										class="small-switch mt-n2"
									>
										<template v-slot:label>
											<span class="ml-n0 mt-4 d-block">{{
												__("Show Paid Invoice")
											}}</span>
										</template>
									</v-switch>
								</v-col>
								<v-col> </v-col>
								<v-col md="3" cols="12">
									<v-btn
										block
										variant="outlined"
										class="pos-secondary-btn"
										prepend-icon="mdi-magnify"
										@click="get_outstanding_invoices"
										>{{ __("Search") }}</v-btn
									>
								</v-col>
							</v-row>
							<v-data-table
								:headers="invoices_headers"
								:items="paginatedInvoices"
								item-key="name"
								class="elevation-1 mt-0"
								show-select
								v-model="selected_invoices"
								:loading="invoices_loading"
								return-object
								checkbox-color="primary"
								@item-selected="onInvoiceSelected"
								hide-default-footer
							>
								<template v-slot:item.grand_total="{ item }">
									{{ currencySymbol(item.currency) }}
									{{ formatCurrency(item.grand_total) }}
								</template>
								<template v-slot:item.outstanding_amount="{ item }">
									<span class="pos-amount-strong"
										>{{ currencySymbol(item.currency) }}
										{{ formatCurrency(item.outstanding_amount) }}</span
									>
								</template>
								<template v-slot:item.actions="{ item }">
									<div class="d-flex ga-2 justify-end">
										<v-btn
											icon="mdi-eye-outline"
											variant="text"
											size="small"
											:aria-label="__('View invoice')"
											@click="view(item.name)"
										></v-btn>
									</div>
								</template>
								<template v-slot:bottom>
									<div class="text-center compact-pagination">
										<span class="text-caption page-info">
											{{
												paginatedInvoices.length
													? (page - 1) * itemsPerPage + 1
													: 0
											}}
											-
											{{
												Math.min(
													page * itemsPerPage,
													outstanding_invoices.length
												)
											}}
											of {{ outstanding_invoices.length }}
										</span>
										<v-pagination
											:total-visible="5"
											v-model="page"
											:length="pageCount"
											density="compact"
											size="small"
										></v-pagination>
									</div>
								</template>
							</v-data-table>
							<v-divider></v-divider>
						</div>
					</div>
					<div
						v-if="
							pos_profile.posa_allow_reconcile_payments &&
							unallocated_payments.length
						"
						class="mb-6"
					>
						<div class="section-header mb-4">
							<v-card class="modern-section-card" variant="flat">
								<v-card-title class="section-title">
									<v-icon class="section-icon" size="24" color="primary"
										>mdi-credit-card-outline</v-icon
									>
									<div class="section-text">
										<div class="section-main-title">{{ __("Payments") }}</div>
										<div
											v-if="total_unallocated_amount"
											class="section-subtitle"
										>
											{{ __("Total Unallocated") }}:
											{{ currencySymbol(pos_profile.currency) }}
											{{ formatCurrency(total_unallocated_amount) }}
										</div>
									</div>
									<div v-if="total_selected_payments" class="section-badge">
										<v-chip color="primary" variant="flat" size="small">
											{{ __("Selected") }}:
											{{ currencySymbol(pos_profile.currency) }}
											{{ formatCurrency(total_selected_payments) }}
										</v-chip>
									</div>
								</v-card-title>
							</v-card>
						</div>
						<v-data-table
							:headers="unallocated_payments_headers"
							:items="paginatedUnallocatedPayments"
							item-key="name"
							class="elevation-1 mt-0"
							:single-select="singleSelect"
							show-select
							v-model="selected_payments"
							return-object
							:loading="unallocated_payments_loading"
							checkbox-color="primary"
							hide-default-footer
						>
							<template v-slot:item.paid_amount="{ item }">
								{{ currencySymbol(item.currency) }}
								{{ formatCurrency(item.paid_amount) }}
							</template>
							<template v-slot:item.unallocated_amount="{ item }">
								<span class="pos-amount-strong">
									{{ currencySymbol(item.currency) }}
									{{ formatCurrency(item.unallocated_amount) }}
								</span>
							</template>
							<template v-slot:bottom>
								<div class="text-center compact-pagination">
									<span class="text-caption page-info">
										{{
											paginatedUnallocatedPayments.length
												? (paymentsPage - 1) * paymentsItemsPerPage + 1
												: 0
										}}
										-
										{{
											Math.min(
												paymentsPage * paymentsItemsPerPage,
												unallocated_payments.length
											)
										}}
										of {{ unallocated_payments.length }}
									</span>

									<v-pagination
										:total-visible="5"
										v-model="paymentsPage"
										:length="paymentsPageCount"
										density="compact"
										size="small"
									></v-pagination>
								</div>
							</template>
						</v-data-table>
						<v-divider></v-divider>
					</div>
					<div v-if="pos_profile.posa_allow_mpesa_reconcile_payments" class="mb-6">
						<div class="section-header mb-4">
							<v-card class="modern-section-card" variant="flat">
								<v-card-title class="section-title">
									<v-icon class="section-icon" size="24" color="primary"
										>mdi-cellphone-nfc</v-icon
									>
									<div class="section-text">
										<div class="section-main-title">
											{{ __("Search Mpesa Payments") }}
										</div>
									</div>
									<div
										v-if="total_selected_mpesa_payments"
										class="section-badge"
									>
										<v-chip color="primary" variant="flat" size="small">
											{{ __("Selected") }}:
											{{ currencySymbol(pos_profile.currency) }}
											{{ formatCurrency(total_selected_mpesa_payments) }}
										</v-chip>
									</div>
								</v-card-title>
							</v-card>
						</div>
						<v-row :align="center" no-gutters class="mb-1">
							<v-col md="4" cols="12" class="mr-1">
								<v-text-field
									density="compact"
									variant="outlined"
									color="primary"
									:label="__('Search by Name')"
									bg-color="surface"
									hide-details
									v-model="mpesa_search_name"
									clearable
								></v-text-field>
							</v-col>
							<v-col md="4" cols="12" class="mr-1">
								<v-text-field
									density="compact"
									variant="outlined"
									color="primary"
									:label="__('Search by Mobile')"
									bg-color="surface"
									hide-details
									v-model="mpesa_search_mobile"
									clearable
								></v-text-field>
							</v-col>
							<v-col> </v-col>
							<v-col md="3" cols="12">
								<v-btn
									block
									variant="outlined"
									class="pos-secondary-btn"
									prepend-icon="mdi-magnify"
									@click="get_draft_mpesa_payments_register"
									>{{ __("Search") }}</v-btn
								>
							</v-col>
						</v-row>
						<v-data-table
							:headers="mpesa_payment_headers"
							:items="paginatedMpesaPayments"
							item-key="name"
							class="elevation-1 mt-0"
							:single-select="singleSelect"
							show-select
							v-model="selected_mpesa_payments"
							:loading="mpesa_payments_loading"
							checkbox-color="primary"
							hide-default-footer
						>
							<template v-slot:item.amount="{ item }">
								<span class="pos-amount-strong">
									{{ currencySymbol(item.currency) }}
									{{ formatCurrency(item.amount) }}
								</span>
							</template>

							<template v-slot:bottom>
								<div class="text-center compact-pagination">
									<span class="text-caption page-info">
										{{
											paginatedMpesaPayments.length
												? (mpesaPage - 1) * mpesaItemsPerPage + 1
												: 0
										}}
										-
										{{
											Math.min(
												mpesaPage * mpesaItemsPerPage,
												mpesa_payments.length
											)
										}}
										of {{ mpesa_payments.length }}
									</span>
									<v-pagination
										:total-visible="5"
										v-model="mpesaPage"
										:length="mpesaPageCount"
										density="compact"
										size="small"
									></v-pagination>
								</div>
							</template>
						</v-data-table>
					</div>
				</v-card>
			</v-col>
			<v-col md="4" cols="12" class="pb-3">
				<v-card
					class="modern-totals-card mx-auto mt-3"
					:style="{
					height:
						'calc(100dvh - var(--v-layout-top, 48px) - var(--pospire-banner-height, 0px) - 24px)',
					'max-height':
						'calc(100dvh - var(--v-layout-top, 48px) - var(--pospire-banner-height, 0px) - 24px)',
				}"
				>
					<div class="totals-header mb-4">
						<v-card class="modern-section-card" variant="flat">
							<v-card-title class="section-title">
								<v-icon class="section-icon" size="24" color="primary"
									>mdi-calculator</v-icon
								>
								<div class="section-text">
									<div class="section-main-title">{{ __("Totals") }}</div>
								</div>
							</v-card-title>
						</v-card>
					</div>
					<div class="totals-content">
						<v-row>
							<v-col md="7" class="mt-1">
								<span>{{ __("Total Invoices:") }}</span>
							</v-col>
							<v-col md="5">
								<v-text-field
									class="pos-num-input"
									variant="outlined"
									density="compact"
									color="primary"
									bg-color="surface"
									hide-details
									:model-value="formatCurrency(total_selected_invoices)"
									readonly
									flat
									:prefix="currencySymbol(pos_profile.currency)"
								></v-text-field>
							</v-col>
						</v-row>

						<v-row v-if="total_selected_payments">
							<v-col md="7" class="mt-1"
								><span>{{ __("Total Payments:") }}</span></v-col
							>
							<v-col md="5">
								<v-text-field
									class="pos-num-input"
									variant="outlined"
									density="compact"
									color="primary"
									bg-color="surface"
									hide-details
									:model-value="formatCurrency(total_selected_payments)"
									readonly
									flat
									:prefix="currencySymbol(pos_profile.currency)"
								></v-text-field>
							</v-col>
						</v-row>

						<v-row v-if="total_selected_mpesa_payments">
							<v-col md="7" class="mt-1"
								><span>{{ __("Total Mpesa:") }}</span></v-col
							>
							<v-col md="5">
								<v-text-field
									class="pos-num-input"
									variant="outlined"
									density="compact"
									color="primary"
									bg-color="surface"
									hide-details
									:model-value="formatCurrency(total_selected_mpesa_payments)"
									readonly
									flat
									:prefix="currencySymbol(pos_profile.currency)"
								></v-text-field>
							</v-col>
						</v-row>

						<v-divider v-if="payment_methods.length"></v-divider>
						<div v-if="pos_profile.posa_allow_make_new_payments" class="mt-6">
							<div class="subsection-header mb-4">
								<v-card class="modern-subsection-card" variant="flat">
									<v-card-title class="subsection-title">
										<v-icon class="subsection-icon" size="20"
											>mdi-cash-multiple</v-icon
										>
										<span class="subsection-text">{{
											__("Make New Payment")
										}}</span>
									</v-card-title>
								</v-card>
							</div>
							<v-row
								v-if="payment_methods.length"
								v-for="method in payment_methods"
								:key="method.row_id"
							>
								<v-col md="7"
									><span class="mt-1">{{ __(method.mode_of_payment) }}:</span>
								</v-col>
								<v-col md="5">
									<v-text-field
										class="pos-num-input"
										variant="outlined"
										density="compact"
										color="primary"
										bg-color="surface"
										hide-details
										v-model.number="method.amount"
										@input="calculateDifference"
										flat
										:prefix="currencySymbol(pos_profile.currency)"
									></v-text-field
								></v-col>
							</v-row>
						</div>

						<v-divider></v-divider>
						<v-divider class="my-4"></v-divider>
						<div class="difference-section">
							<v-row>
								<v-col md="7">
									<div class="difference-label">{{ __("Difference:") }}</div>
									<span
										v-if="total_selected_invoices"
										class="pos-diff-pill"
										:class="Number(total_of_diff) === 0 ? 'pos-diff-pill--ok' : 'pos-diff-pill--warn'"
									>
										<v-icon size="14" aria-hidden="true">{{
											Number(total_of_diff) === 0 ? "mdi-check" : "mdi-alert-circle-outline"
										}}</v-icon>
										{{ Number(total_of_diff) === 0 ? __("Fully allocated") : __("Not balanced") }}
									</span>
								</v-col>
								<v-col md="5">
									<v-text-field
										class="pos-num-input pos-diff-input"
										variant="outlined"
										density="compact"
										color="primary"
										bg-color="surface"
										hide-details
										:model-value="formatCurrency(total_of_diff)"
										flat
										readonly
										:prefix="currencySymbol(pos_profile.currency)"
									></v-text-field>
								</v-col>
							</v-row>
						</div>
					</div>
					<!-- Normal footer at the bottom of the card; the old absolute overlay could cover the Difference box. -->
					<div class="pos-totals-footer">
						<v-btn
							block
							variant="flat"
							class="pos-submit-btn"
							:loading="submittingPayment"
							:disabled="submittingPayment"
							@click="submit"
						>
							{{ __("Submit") }}
						</v-btn>
					</div>
				</v-card>
			</v-col>
		</v-row>
	</div>
</template>

<script>
import { call } from "@/utils/call";
import { toast } from "vue3-toastify";

import format from "@/utils/format";
import { playSound } from "@/utils/sounds";
import Customer from "@/components/pos/Customer.vue";
import PaidInvoice from "@/components/pos/PaidInvoice.vue";
import UpdateCustomer from "@/components/pos/UpdateCustomer.vue";

import busListeners from "@/utils/busListeners";
export default {
	mixins: [format, busListeners],
	data: function () {
		return {
			page: 1,
			itemsPerPage: 5,
			paymentsPage: 1,
			paymentsItemsPerPage: 5,
			mpesaPage: 1,
			mpesaItemsPerPage: 5,
			dialog: false,
			include_paid: false,
			pos_profile: "",
			pos_opening_shift: "",
			customer_name: "",
			customer_info: "",
			company: "",
			singleSelect: false,
			submittingPayment: false,
			invoices_loading: false,
			unallocated_payments_loading: false,
			mpesa_payments_loading: false,
			payment_methods: [],
			outstanding_invoices: [],
			unallocated_payments: [],
			mpesa_payments: [],
			selected_invoices: [],
			selected_payments: [],
			selected_mpesa_payments: [],
			pos_profiles_list: [],
			pos_profile_search: "",
			payment_methods_list: [],
			mpesa_searchname: "",
			mpesa_search_mobile: "",
			invoices_headers: [
				{
					title: __("Invoice"),
					align: "start",
					sortable: true,
					key: "name",
				},
				{
					title: __("Customer"),
					align: "start",
					sortable: true,
					key: "customer_name",
				},
				{
					title: __("Date"),
					align: "start",
					sortable: true,
					key: "posting_date",
				},
				{
					title: __("Due Date"),
					align: "start",
					sortable: true,
					key: "due_date",
				},
				{
					title: __("Total"),
					align: "end",
					sortable: true,
					key: "grand_total",
				},
				{
					title: __("Outstanding"),
					align: "end",
					sortable: true,
					key: "outstanding_amount",
				},
				{
					title: __("Actions"),
					align: "end",
					sortable: false,
					key: "actions",
				},
			],
			unallocated_payments_headers: [
				{
					title: __("Payment ID"),
					align: "start",
					sortable: true,
					key: "name",
				},
				{
					title: __("Customer"),
					align: "start",
					sortable: true,
					key: "customer_name",
				},
				{
					title: __("Date"),
					align: "start",
					sortable: true,
					key: "posting_date",
				},
				{
					title: __("Mode"),
					align: "start",
					sortable: true,
					key: "mode_of_payment",
				},
				{
					title: __("Paid"),
					align: "end",
					sortable: true,
					key: "paid_amount",
				},
				{
					title: __("Unallocated"),
					align: "end",
					sortable: true,
					key: "unallocated_amount",
				},
			],
			mpesa_payment_headers: [
				{
					title: __("Payment ID"),
					align: "start",
					sortable: true,
					key: "transid",
				},
				{
					title: __("Full Name"),
					align: "start",
					sortable: true,
					key: "full_name",
				},
				{
					title: __("Mobile Number"),
					align: "start",
					sortable: true,
					key: "mobile_no",
				},
				{
					title: __("Date"),
					align: "start",
					sortable: true,
					key: "posting_date",
				},
				{
					title: __("Amount"),
					align: "end",
					sortable: true,
					key: "amount",
				},
			],
		};
	},

	components: {
		Customer,
		UpdateCustomer,
		PaidInvoice,
	},

	methods: {
		async check_opening_entry() {
			var vm = this;
			const r = await call("pospire.pospire.api.posapp.check_opening_shift", {
				user: window.user,
			});
			if (r) {
				this.pos_profile = r.pos_profile;
				this.pos_opening_shift = r.pos_opening_shift;
				this.company = r.company.name;
				vm.eventBus.emit("payments_register_pos_profile", r);
				vm.eventBus.emit("set_company", r.company);
				this.set_payment_methods();
				this.pos_profile_search = r.pos_profile.name;
				this.pos_profiles_list.push(this.pos_profile_search);
				this.payment_methods_list = [];
				this.pos_profile.payments.forEach((element) => {
					this.payment_methods_list.push(element.mode_of_payment);
				});
				this.get_available_pos_profiles();
				this.get_outstanding_invoices();
				this.get_draft_mpesa_payments_register();
			} else {
				this.create_opening_voucher();
			}
		},
		async view(id) {
			var vm = this;
			const r = await call("pospire.pospire.api.posapp.search_invoices_with_items", {
				invoice_name: id,
				company: vm.company,
			});
			if (r && r.length > 0 && r[0].items) {
				vm.eventBus.emit("open_paid", r[0].items);
			} else {
				toast.warn(__(`Invoice has no items`, [id]));
			}
			//const found = books.value.find(book => book.id === id)
		},

		calculateDifference() {
		},
		async get_available_pos_profiles() {
			if (!this.pos_profile.posa_allow_mpesa_reconcile_payments) return;
			const r = await call("pospire.pospire.api.payment_entry.get_available_pos_profiles", {
				company: this.company,
				currency: this.pos_profile.currency,
			});
			if (r) {
				this.pos_profiles_list = r;
			}
		},
		create_opening_voucher() {
			this.dialog = true;
		},
		async fetch_customer_details() {
			var vm = this;
			if (this.customer_name) {
				const r = await call("pospire.pospire.api.posapp.get_customer_info", {
					customer: vm.customer_name,
				});
				if (r) {
					vm.customer_info = {
						...r,
					};
					vm.set_mpesa_search_params();
					vm.eventBus.emit("set_customer_info_to_edit", vm.customer_info);
				}
			}
		},
		onInvoiceSelected(event) {
			this.eventBus.emit("set_customer", event.item.customer);
		},
		async get_outstanding_invoices() {
			this.invoices_loading = true;
			const r = await call("pospire.pospire.api.payment_entry.get_outstanding_invoices", {
				customer: this.customer_name,
				company: this.company,
				currency: this.pos_profile.currency,
				pos_profile_name: this.pos_profile_search,
				include_paid: this.include_paid,
			});
			if (r) {
				this.outstanding_invoices = r;
				this.invoices_loading = false;
			}
		},
		async get_unallocated_payments() {
			if (!this.pos_profile.posa_allow_reconcile_payments) return;
			this.unallocated_payments_loading = true;
			if (!this.customer_name) {
				this.unallocated_payments = [];
				this.unallocated_payments_loading = false;
				return;
			}
			const r = await call("pospire.pospire.api.payment_entry.get_unallocated_payments", {
				customer: this.customer_name,
				company: this.company,
				currency: this.pos_profile.currency,
			});
			if (r) {
				this.unallocated_payments = r;
				this.unallocated_payments_loading = false;
			}
		},
		set_mpesa_search_params() {
			if (!this.pos_profile.posa_allow_mpesa_reconcile_payments) return;
			if (!this.customer_name) return;
			this.mpesa_search_name = this.customer_info.customer_name.split(" ")[0];
			if (this.customer_info.mobile_no) {
				this.mpesa_search_mobile =
					this.customer_info.mobile_no.substring(0, 4) +
					" ***** " +
					this.customer_info.mobile_no.substring(9);
			}
		},
		async get_draft_mpesa_payments_register() {
			if (!this.pos_profile.posa_allow_mpesa_reconcile_payments) return;
			const vm = this;
			this.mpesa_payments_loading = true;
			const r = await call("pospire.pospire.api.m_pesa.get_mpesa_draft_payments", {
				company: vm.company,
				mode_of_payment: null,
				full_name: vm.mpesa_search_name || null,
				mobile_no: vm.mpesa_search_mobile || null,
				payment_methods_list: vm.payment_methods_list,
			});
			if (r) {
				vm.mpesa_payments = r;
			} else {
				vm.mpesa_payments = [];
			}
			vm.mpesa_payments_loading = false;
		},
		set_payment_methods() {
			// get payment methods from pos profile
			if (!this.pos_profile.posa_allow_make_new_payments) return;
			this.payment_methods = [];
			this.pos_profile.payments.forEach((method) => {
				this.payment_methods.push({
					mode_of_payment: method.mode_of_payment,
					amount: 0,
					row_id: method.name,
				});
			});
		},
		clear_all(with_customer_info = true) {
			this.customer_name = "";
			if (with_customer_info) {
				this.customer_info = "";
			}
			this.mpesa_search_mobile = "";
			this.mpesa_search_name = "";
			this.mpesa_payments = [];
			this.selected_mpesa_payments = [];
			this.outstanding_invoices = [];
			this.unallocated_payments = [];
			this.selected_invoices = [];
			this.selected_payments = [];
			this.selected_mpesa_payments = [];
			this.set_payment_methods();
		},
		async submit() {
			if (this.submittingPayment) return;
			const customer = this.customer_name;
			const vm = this;
			if (!customer) {
				toast.error(__("Please select a customer"));
				return;
			}
			if (
				this.total_selected_payments == 0 &&
				this.total_selected_mpesa_payments == 0 &&
				this.total_payment_methods == 0
			) {
				toast.error(__("Please make a payment or select a payment"));
				return;
			}
			if (this.total_selected_payments > 0 && this.selected_invoices.length == 0) {
				toast.error(__("Please select an invoice"));
				return;
			}

			this.submittingPayment = true;
			try {
				this.payment_methods.forEach((payment) => {
					payment.amount = flt(payment.amount);
				});

				const payload = {};
				payload.customer = customer;
				payload.company = this.company;
				payload.currency = this.pos_profile.currency;
				payload.pos_opening_shift_name = this.pos_opening_shift.name;
				payload.pos_profile_name = this.pos_profile.name;
				payload.pos_profile = this.pos_profile;
				payload.payment_methods = this.payment_methods;
				payload.selected_invoices = this.selected_invoices;
				payload.selected_payments = this.selected_payments;
				payload.total_selected_invoices = flt(this.total_selected_invoices);
				payload.selected_mpesa_payments = this.selected_mpesa_payments;
				payload.total_selected_payments = flt(this.total_selected_payments);
				payload.total_payment_methods = flt(this.total_payment_methods);
				payload.total_selected_mpesa_payments = flt(this.total_selected_mpesa_payments);

				const r = await call("pospire.pospire.api.payment_entry.process_pos_payment", { payload });
				if (r) {
					playSound("submit");
					vm.clear_all(false);
					vm.customer_name = customer;
					vm.get_outstanding_invoices();
					vm.get_unallocated_payments();
					vm.set_mpesa_search_params();
					vm.get_draft_mpesa_payments_register();
				}
			} finally {
				this.submittingPayment = false;
			}
		},
	},

	computed: {
		pageCount() {
			return Math.ceil(this.outstanding_invoices.length / this.itemsPerPage);
		},
		paginatedInvoices() {
			const start = (this.page - 1) * this.itemsPerPage;
			const end = start + this.itemsPerPage;
			return this.outstanding_invoices.slice(start, end);
		},
		paymentsPageCount() {
			return Math.ceil(this.unallocated_payments.length / this.paymentsItemsPerPage);
		},
		paginatedUnallocatedPayments() {
			const start = (this.paymentsPage - 1) * this.paymentsItemsPerPage;
			const end = start + this.paymentsItemsPerPage;
			return this.unallocated_payments.slice(start, end);
		},

		mpesaPageCount() {
			return Math.ceil(this.mpesa_payments.length / this.mpesaItemsPerPage);
		},
		paginatedMpesaPayments() {
			const start = (this.mpesaPage - 1) * this.mpesaItemsPerPage;
			const end = start + this.mpesaItemsPerPage;
			return this.mpesa_payments.slice(start, end);
		},
		total_outstanding_amount() {
			return this.outstanding_invoices.reduce(
				(acc, cur) => acc + flt(cur.outstanding_amount),
				0
			);
		},
		total_unallocated_amount() {
			return this.unallocated_payments.reduce(
				(acc, cur) => acc + flt(cur.unallocated_amount),
				0
			);
		},
		total_selected_invoices() {
			return this.selected_invoices.reduce(
				(acc, cur) => acc + flt(cur.outstanding_amount),
				0
			);
		},
		total_selected_payments() {
			return this.selected_payments.reduce(
				(acc, cur) => acc + flt(cur.unallocated_amount),
				0
			);
		},
		total_selected_mpesa_payments() {
			return this.selected_mpesa_payments.reduce((acc, cur) => acc + flt(cur.amount), 0);
		},
		total_payment_methods() {
			return this.payment_methods.reduce((acc, cur) => acc + flt(cur.amount), 0);
		},
		total_of_diff() {
			return flt(
				this.total_selected_invoices -
					this.total_selected_payments -
					this.total_selected_mpesa_payments -
					this.total_payment_methods
			);
		},
	},

	mounted: function () {
		this.$nextTick(function () {
			this.check_opening_entry();
			this.onBus("update_customer", (customer_name) => {
				this.clear_all(true);
				this.customer_name = customer_name;
				this.fetch_customer_details();
				this.get_outstanding_invoices();
				this.get_unallocated_payments();
				this.get_draft_mpesa_payments_register();
			});
			this.onBus("fetch_customer_details", () => {
				this.fetch_customer_details();
			});
		});
	},
};
</script>

<style scoped>
/*
 * Customer Payments page, POSpire UI redesign (Redmine #35402).
 * Same tokens as the POS screen: flat white cards with the dark outline,
 * one outlined input style, right-aligned amounts, teal Submit.
 */
.modern-payments-card,
.modern-totals-card {
	border-radius: var(--pos-radius-lg);
	background: var(--pos-surface) !important;
	border: 1px solid var(--pos-border);
	box-shadow: var(--pos-shadow-sm) !important;
	padding: var(--pos-space-5);
}

.modern-totals-card {
	display: flex;
	flex-direction: column;
	overflow-y: auto;
}

.modern-payments-content {
	padding: 0;
}

.customer-section-wrapper {
	/* Room for the outlined field's floating label */
	padding-top: var(--pos-space-2);
}

/* Section headers: plain title row, no tinted card */
.section-header {
	margin-bottom: var(--pos-space-3);
}

.modern-section-card,
.modern-subsection-card {
	background: transparent !important;
	border: 0;
	border-radius: 0;
}

.section-title,
.subsection-title {
	display: flex;
	align-items: center;
	gap: var(--pos-space-3);
	padding: 0 !important;
	white-space: normal;
}

.section-icon,
.subsection-icon {
	color: var(--pos-primary-text) !important;
	background: var(--pos-primary-tint);
	border-radius: var(--pos-radius-md);
	padding: 6px;
}

.section-text {
	flex: 1;
	min-width: 0;
}

.section-main-title {
	font-size: var(--pos-font-section);
	font-weight: 700;
	color: var(--pos-text);
	line-height: 1.3;
}

.section-subtitle {
	font-size: 13px;
	color: var(--pos-text-secondary);
	margin-top: 2px;
}

.section-badge {
	margin-left: auto;
}

.section-badge :deep(.v-chip) {
	background: var(--pos-primary-tint) !important;
	color: var(--pos-primary-text) !important;
	font-weight: 700;
	border-radius: 999px;
}

.subsection-header {
	margin: var(--pos-space-5) 0 var(--pos-space-3);
}

.subsection-text {
	font-size: 14px;
	font-weight: 700;
	color: var(--pos-text);
}

.totals-header {
	border-bottom: 1px solid var(--pos-divider);
	padding-bottom: var(--pos-space-3);
	margin-bottom: var(--pos-space-4) !important;
}

.totals-content {
	flex: 1 0 auto;
	color: var(--pos-text);
	font-size: 14px;
}

/* One input style: outlined, 40px, amounts right-aligned and bold */
.pos-num-input :deep(.v-field) {
	border-radius: var(--pos-radius-md);
	--v-field-padding-start: 12px;
}

.pos-num-input :deep(.v-field__outline) {
	color: var(--pos-border);
	--v-field-border-opacity: 1;
}

.pos-num-input :deep(input) {
	text-align: right;
	font-weight: 600;
	font-variant-numeric: tabular-nums;
	color: var(--pos-text);
}

/* Difference: the strongest figure on the page */
.difference-section {
	background: var(--pos-bg);
	border-radius: var(--pos-radius-lg);
	padding: var(--pos-space-4);
	border: 0;
}

.difference-label {
	font-size: 13px;
	font-weight: 700;
	color: var(--pos-text-secondary);
}

.pos-diff-input :deep(input) {
	font-size: var(--pos-font-total);
	font-weight: 700;
	min-height: 52px;
}

.pos-diff-pill {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	margin-top: var(--pos-space-2);
	padding: 2px 10px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 700;
}

.pos-diff-pill--ok {
	background: var(--pos-success-tint);
	color: #15803d;
}

.pos-diff-pill--warn {
	background: var(--pos-warning-tint);
	color: #b45309;
}

.v-theme--dark .pos-diff-pill--ok {
	color: var(--pos-success);
}

.v-theme--dark .pos-diff-pill--warn {
	color: var(--pos-warning);
}

/* Footer: Submit sits under the totals, never over them */
.pos-totals-footer {
	margin-top: auto;
	padding-top: var(--pos-space-4);
}

.pos-submit-btn.v-btn {
	height: 52px;
	border-radius: var(--pos-radius-md);
	background: var(--pos-primary-fill);
	color: var(--pos-on-primary);
	font-size: 18px;
	font-weight: 700;
	letter-spacing: 0;
	text-transform: none;
	box-shadow: var(--pos-shadow-sm);
}

.pos-submit-btn.v-btn.v-btn--disabled {
	background: var(--pos-divider);
	color: var(--pos-text-secondary);
}

/* Search: secondary button, white with the dark outline and teal text */
.pos-secondary-btn.v-btn {
	height: 40px;
	border: 1px solid var(--pos-border);
	border-radius: var(--pos-radius-md);
	background: var(--pos-surface);
	color: var(--pos-primary-text);
	font-weight: 700;
	letter-spacing: 0;
	text-transform: none;
}

.pos-submit-btn.v-btn:focus-visible,
.pos-secondary-btn.v-btn:focus-visible {
	outline: 2px solid var(--pos-primary);
	outline-offset: 2px;
}

@media (hover: hover) and (pointer: fine) {
	.pos-submit-btn.v-btn:hover {
		background: var(--pos-primary-hover);
	}

	.pos-secondary-btn.v-btn:hover {
		border-color: var(--pos-primary);
	}
}

/* Tables: dark outline, small uppercase headers, light row lines */
.v-data-table {
	border-radius: var(--pos-radius-lg) !important;
	overflow: hidden;
	border: 1px solid var(--pos-border) !important;
	box-shadow: none !important;
}

.v-data-table :deep(thead th) {
	font-size: 11px !important;
	font-weight: 700 !important;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--pos-text) !important;
	background: var(--pos-bg) !important;
}

.v-data-table :deep(tbody td) {
	border-bottom: 1px solid var(--pos-divider) !important;
}

.pos-amount-strong {
	font-weight: 700;
	color: var(--pos-text);
	font-variant-numeric: tabular-nums;
}
</style>
