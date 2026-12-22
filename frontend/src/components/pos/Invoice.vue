<template>
	<div class="pos-panel-container">
		<v-dialog v-model="cancel_dialog" max-width="480px" persistent>
			<v-card class="pospire-modal">
				<v-card-title class="pospire-modal-header">
					<div class="pospire-modal-icon icon-warning">
						<v-icon size="24">mdi-alert-circle-outline</v-icon>
					</div>
					<div>
						<div class="pospire-modal-title">{{ __("Cancel Sale?") }}</div>
					</div>
				</v-card-title>
				<v-card-text class="pospire-modal-body">
					{{
						__(
							"This will cancel and delete the current sale. To save it as a draft, use 'Save and Clear' instead.",
						)
					}}
				</v-card-text>
				<v-card-actions class="pospire-modal-actions">
					<v-spacer></v-spacer>
					<v-btn class="pospire-modal-btn-secondary" @click="cancel_dialog = false">
						<v-icon start size="18">mdi-arrow-left</v-icon>
						{{ __("Go Back") }}
					</v-btn>
					<v-btn
						class="btn-danger"
						:loading="cancellingInvoice"
						:disabled="cancellingInvoice"
						@click="cancel_invoice"
					>
						<v-icon start size="18">mdi-close-circle-outline</v-icon>
						{{ __("Cancel Sale") }}
					</v-btn>
				</v-card-actions>
			</v-card>
		</v-dialog>

		<v-dialog v-model="clear_cart_dialog" max-width="480px" persistent>
			<v-card class="pospire-modal">
				<v-card-title class="pospire-modal-header">
					<div class="pospire-modal-icon icon-warning">
						<v-icon size="24">mdi-alert-circle-outline</v-icon>
					</div>
					<div>
						<div class="pospire-modal-title">{{ __("Clear cart?") }}</div>
					</div>
				</v-card-title>
				<v-card-text class="pospire-modal-body">
					{{
						__(
							"This removes all items from the cart. The customer and the rest of the bill stay as they are.",
						)
					}}
				</v-card-text>
				<v-card-actions class="pospire-modal-actions">
					<v-spacer></v-spacer>
					<v-btn class="pospire-modal-btn-secondary" @click="clear_cart_dialog = false">
						<v-icon start size="18">mdi-arrow-left</v-icon>
						{{ __("Go Back") }}
					</v-btn>
					<v-btn
						class="btn-danger"
						:loading="clearingCart"
						:disabled="clearingCart"
						@click="clear_cart"
					>
						<v-icon start size="18">mdi-trash-can-outline</v-icon>
						{{ __("Clear Cart") }}
					</v-btn>
				</v-card-actions>
			</v-card>
		</v-dialog>

		<ApprovalDialog
			v-if="approval_dialog.show"
			v-model="approval_dialog.show"
			:action-type="approval_dialog.action_type"
			:action-config="approval_dialog.action_config"
			:remote-approval-enabled="
				!!(approval_config && approval_config.remote_approval_enabled)
			"
			:managers="approval_config && approval_config.managers ? approval_config.managers : []"
			:pos-profile="pos_profile && pos_profile.name ? pos_profile.name : ''"
			:pos-opening-shift="
				pos_opening_shift && pos_opening_shift.name ? pos_opening_shift.name : ''
			"
			:item-code="approval_dialog.item_code"
			:item-name="approval_dialog.item_name"
			:original-value="approval_dialog.original_value"
			:requested-value="approval_dialog.requested_value"
			:value-field-label="approval_dialog.value_field_label"
			:invoice-name="invoice_doc && invoice_doc.name ? invoice_doc.name : null"
			:currency="pos_profile ? pos_profile.currency : ''"
			@approved="on_approval_approved"
			@rejected="on_approval_rejected"
		/>

		<v-card class="cards my-0 py-0 bg-grey-lighten-5 pos-scrollable-content">
			<!-- Fixed Customer Selector Section (Fixed at Top) -->
			<div class="invoice-header-section">
				<v-row align="center" no-gutters class="px-3 py-2">
					<!-- Customer: 8/10 cols with sales order (return/non-return), 10/12 without -->
					<v-col
						:cols="
							$vuetify.display.mdAndDown
								? 12
								: pos_profile.posa_allow_sales_order
									? invoice_doc.is_return
										? 8
										: 10
									: invoice_doc.is_return
										? 10
										: 12
						"
						class="pr-2"
					>
						<Customer />
					</v-col>
					<!-- Type: 2 cols (only shown when sales order enabled) -->
					<v-col
						v-if="pos_profile.posa_allow_sales_order"
						:cols="$vuetify.display.mdAndDown ? 12 : 2"
						class="px-2"
					>
						<v-select
							density="compact"
							hide-details
							variant="outlined"
							color="primary"
							bg-color="surface"
							:items="invoiceTypes"
							:label="__('Type')"
							v-model="invoiceType"
							:disabled="invoiceType == 'Return'"
						/>
					</v-col>
					<!-- Return Mode Badge -->
					<v-col
						v-if="invoice_doc.is_return"
						:cols="$vuetify.display.mdAndDown ? 12 : 2"
						:class="
							$vuetify.display.mdAndDown
								? 'py-1'
								: 'pb-0 mb-0 pt-0 d-flex align-center'
						"
					>
						<v-chip
							color="error"
							variant="flat"
							size="default"
							class="font-weight-bold"
						>
							<v-icon start size="small">mdi-arrow-u-left-bottom</v-icon>
							{{ __("RETURN MODE") }}
						</v-chip>
					</v-col>
				</v-row>

				<v-row
					align="center"
					class="items px-2 py-1 mt-4 pt-0 flex-wrap"
					:class="$vuetify.display.mdAndDown ? 'pa-2' : ''"
					v-if="pos_profile.posa_use_delivery_charges || pos_profile.posa_allow_change_posting_date"
					:style="{
						rowGap: $vuetify.display.mdAndDown ? '0' : '12px',
						flex: '0 0 auto',
					}"
				>
					<v-col
						v-if="pos_profile.posa_use_delivery_charges"
						:cols="$vuetify.display.mdAndDown ? 12 : 3"
						:class="$vuetify.display.mdAndDown ? '0' : 'pb-0 mb-0 pt-0'"
					>
						<v-autocomplete
							density="compact"
							clearable
							auto-select-first
							variant="outlined"
							color="primary"
							:label="__('Delivery Charges')"
							v-model="selected_delivery_charge"
							:items="delivery_charges"
							item-title="name"
							item-value="name"
							return-object
							bg-color="surface"
							:no-data-text="__('Charges not found')"
							hide-details
							:customFilter="deliveryChargesFilter"
							@update:model-value="update_delivery_charges()"
						>
							<template v-slot:item="{ props, item }">
								<v-list-item v-bind="props">
									<v-list-item-title class="text-primary text-subtitle-1">
										{{ item.raw.name }}
									</v-list-item-title>
									<v-list-item-subtitle>
										Rate: {{ item.raw.rate }}
									</v-list-item-subtitle>
								</v-list-item>
							</template>
						</v-autocomplete>
					</v-col>
					<v-col
						v-if="pos_profile.posa_use_delivery_charges"
						:cols="$vuetify.display.mdAndDown ? 12 : 3"
						:class="$vuetify.display.mdAndDown ? '0' : 'pb-0 mb-0 pt-0'"
					>
						<v-text-field
							density="compact"
							variant="outlined"
							color="primary"
							:label="__('Delivery Charges Rate')"
							bg-color="surface"
							hide-details
							:model-value="formatCurrency(delivery_charges_rate)"
							:prefix="currencySymbol(pos_profile.currency)"
							readonly
						></v-text-field>
					</v-col>
					<v-col
						v-if="pos_profile.posa_allow_change_posting_date"
						:cols="$vuetify.display.mdAndDown ? 12 : 3"
						:class="$vuetify.display.mdAndDown ? '0' : 'pb-0 mb-0 pr-0 pt-0'"
					>
						<v-menu
							ref="invoice_posting_date"
							v-model="invoice_posting_date"
							:close-on-content-click="false"
							transition="scale-transition"
							density="default"
						>
							<template v-slot:activator="{ props }">
								<v-text-field
									v-model="posting_date"
									:label="__('Posting Date')"
									readonly
									variant="outlined"
									density="compact"
									bg-color="surface"
									clearable
									color="primary"
									hide-details
									v-bind="props"
								/>
							</template>
							<v-date-picker
								v-model="raw_posting_date"
								no-title
								scrollable
								color="primary"
								:min="datetime.add_days(datetime.now_date(), -7)"
								:max="datetime.add_days(datetime.now_date(), 7)"
								@update:model-value="onPostingDateChange"
								@input="invoice_posting_date = false"
							/>
						</v-menu>
					</v-col>
				</v-row>
			</div>

			<!-- Scrollable Cart Section (Fixed Height) -->
			<div class="invoice-cart-section">
				<v-data-table
					:headers="cart_headers"
					:items="items.filter((item) => !item.posa_deleted)"
					v-model:expanded="expanded"
					item-value="posa_row_id"
					class="elevation-1"
					:items-per-page="itemsPerPage"
					hide-default-footer
					@item-expanded="preserveItemState"
				>
					<template v-slot:item.item_name="{ item }">
						<div class="pos-cart-item">
							<div class="pos-cart-thumb">
								<ItemImage :src="item.image" :name="item.item_name" compact />
							</div>
							<div class="pos-cart-name">
								<div class="pos-cart-name__title">
									{{ item.item_name }}
									<span v-if="item.posa_is_offer || item.posa_is_replace" class="pos-offer-tag">{{
										__("Offer")
									}}</span>
								</div>
								<div v-if="pos_profile.posa_display_item_code" class="pos-cart-name__code">
									{{ item.item_code }}
								</div>
							</div>
						</div>
					</template>
					<template v-slot:item.qty="{ item }">
						<div class="pos-qty-stepper">
							<div class="pos-qty-group">
							<v-btn
								variant="text"
								icon
								class="pos-step-btn"
								:aria-label="__('Decrease quantity')"
								:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
								@click.stop="subtract_one(item)"
							>
								<v-icon size="20">mdi-minus</v-icon>
							</v-btn>
							<v-text-field
								class="pos-qty-field"
								density="compact"
								variant="outlined"
								color="primary"
								:label="__('')"
								bg-color="surface"
								hide-details
								:model-value="
									formatFloat(
										invoice_doc.is_return ? Math.abs(item.qty) : item.qty,
									)
								"
								:prefix="invoice_doc.is_return ? '-' : ''"
								@change="[
									this.setReturnQty(
										item,
										typeof $event === 'object' ? $event.target.value : $event,
									),
									this.resetDiscountOnQtyChange(item),
								]"
								:rules="[isNumber]"
								:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
							>
							</v-text-field>
							<v-btn
								variant="text"
								icon
								class="pos-step-btn"
								:aria-label="__('Increase quantity')"
								:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
								@click.stop="add_one(item)"
							>
								<v-icon size="20">mdi-plus</v-icon>
							</v-btn>
							</div>
							<!-- Return qty limit indicator -->
							<div
								v-if="invoice_doc.is_return && item.max_returnable_qty"
								class="return-qty-indicator mt-1"
							>
								<div class="text-caption text-grey d-flex justify-space-between">
									<span>{{ __("Max") }}: {{ item.max_returnable_qty }}</span>
									<span
										v-if="item.already_returned_qty > 0"
										class="text-warning"
									>
										{{ __("Returned") }}: {{ item.already_returned_qty }}
									</span>
								</div>
								<v-progress-linear
									:model-value="
										(Math.abs(item.qty) / item.max_returnable_qty) * 100
									"
									:color="
										Math.abs(item.qty) === item.max_returnable_qty
											? 'success'
											: 'primary'
									"
									height="3"
									rounded
								></v-progress-linear>
							</div>
						</div>
					</template>
					<template v-slot:item.rate="{ item }">
						<v-text-field
							:key="'grid-rate-' + item.item_code + '-' + approval_rejection_key"
							class="pos-num-field"
							density="compact"
							variant="outlined"
							color="primary"
							:label="__('')"
							bg-color="surface"
							hide-details
							:prefix="currencySymbol(pos_profile.currency)"
							:model-value="formatCurrency(item.rate)"
							@change="on_rate_change_grid(item, $event)"
							:rules="[isNumber]"
							id="gridRate"
							:disabled="
								!!item.posa_is_offer ||
								!!item.posa_is_replace ||
								!!item.posa_offer_applied ||
								!pos_profile.posa_allow_user_to_edit_rate ||
								!!invoice_doc.is_return
									? true
									: false
							"
						>
						</v-text-field>
					</template>
					<template v-slot:item.amount="{ item }">
						<v-text-field
							class="pos-num-field"
							density="compact"
							variant="outlined"
							color="primary"
							:label="__('')"
							bg-color="surface"
							hide-details
							:prefix="
								invoice_doc.is_return
									? '-' + currencySymbol(pos_profile.currency)
									: currencySymbol(pos_profile.currency)
							"
							:model-value="formatCurrency(Math.abs(item.qty * item.rate) || 0.0)"
							@change="[
								updateItemTotal(item, $event),
								resetDiscountOnQtyChange(item),
							]"
							:disabled="
								!pos_profile.custom_allow_user_to_edit_item_total ||
								invoice_doc.is_return
							"
						></v-text-field>
					</template>
					<template v-slot:item.discount_percentage="{ item }">
						<span v-if="Number(item.discount_percentage) > 0" class="pos-discount-pill">
							{{ formatFloat(item.discount_percentage) }}%
						</span>
						<span v-else class="pos-discount-none">–</span>
					</template>
					<template v-slot:item.posa_is_offer="{ item }">
						<v-checkbox-btn
							:model-value="!!item.posa_is_offer || !!item.posa_is_replace"
							class="center"
							disabled
						></v-checkbox-btn>
					</template>

					<template v-slot:item.actions="{ item }">
						<div class="pos-cart-actions">
						<!-- Opens the item detail row (UOM, discount %, price list rate, batch/serial), the old expand chevron. -->
						<v-tooltip
							:text="expanded.includes(item.posa_row_id) ? __('Hide item details') : __('Edit item details')"
							location="top"
						>
							<template v-slot:activator="{ props }">
								<v-btn
									v-bind="props"
									variant="text"
									size="small"
									icon
									class="pos-edit-btn"
									:aria-label="__('Edit item')"
									:aria-expanded="expanded.includes(item.posa_row_id) ? 'true' : 'false'"
									@click.stop="toggle_row_edit(item)"
								>
									<v-icon>{{
										expanded.includes(item.posa_row_id) ? "mdi-chevron-up" : "mdi-pencil-outline"
									}}</v-icon>
								</v-btn>
							</template>
						</v-tooltip>
						<v-tooltip :text="__('Delete Item')" location="top">
							<template v-slot:activator="{ props }">
								<v-btn
									v-bind="props"
									variant="text"
									color="error"
									size="small"
									icon
									:disabled="
										!!item.posa_is_offer ||
										!!item.posa_is_replace ||
										delete_blocked
									"
									:aria-label="__('Delete Item')"
									@click.stop="on_remove_item(item)"
								>
									<v-icon>mdi-trash-can-outline</v-icon>
								</v-btn>
							</template>
						</v-tooltip>
						</div>
					</template>

					<template v-slot:expanded-row="{ columns: headers, item }">
						<td :colspan="headers.length" class="ma-0 pa-0">
							<v-row class="ma-0 pa-0 align-center">
								<v-spacer></v-spacer>

								<!-- Quantity Stepper -->
								<v-col cols="auto" class="d-flex align-center">
									<div class="pos-qty-group">
										<v-btn
											variant="text"
											icon
											class="pos-step-btn"
											:aria-label="__('Decrease quantity')"
											:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
											@click.stop="subtract_one(item)"
										>
											<v-icon size="20">mdi-minus</v-icon>
										</v-btn>
										<span class="pos-qty-value qty-display" :class="{ 'animate-numberPop': item.qty_changed }">
											{{ invoice_doc.is_return ? "-" + Math.abs(item.qty) : item.qty }}
										</span>
										<v-btn
											variant="text"
											icon
											class="pos-step-btn"
											:aria-label="__('Increase quantity')"
											:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
											@click.stop="add_one(item)"
										>
											<v-icon size="20">mdi-plus</v-icon>
										</v-btn>
									</div>
								</v-col>
							</v-row>

							<v-row class="ma-0 pa-0">
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Item Code')"
										bg-color="surface"
										hide-details
										v-model="item.item_code"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('QTY')"
										bg-color="surface"
										hide-details
										:model-value="formatFloat(item.qty)"
										@change="[
											setFormatedFloat(item, 'qty', null, false, $event),
											calc_stock_qty(
												item,
												typeof $event === 'object'
													? $event.target.value
													: $event,
											),
											resetDiscountOnQtyChange(item),
										]"
										:rules="[isNumber]"
										:disabled="!!item.posa_is_offer || !!item.posa_is_replace"
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-select
										density="compact"
										bg-color="surface"
										:label="__('UOM')"
										v-model="item.uom"
										:items="item.item_uoms"
										variant="outlined"
										item-title="uom"
										item-value="uom"
										hide-details
										@update:model-value="calc_uom(item, $event)"
										:disabled="
											!!invoice_doc.is_return ||
											!!item.posa_is_offer ||
											!!item.posa_is_replace
										"
									>
									</v-select>
								</v-col>
								<v-col cols="4">
									<v-text-field
										:key="
											'rate-' + item.item_code + '-' + approval_rejection_key
										"
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Rate')"
										bg-color="surface"
										hide-details
										:prefix="currencySymbol(pos_profile.currency)"
										:model-value="formatCurrency(item.rate)"
										@change="on_rate_change(item, $event)"
										:rules="[isNumber]"
										id="rate"
										:disabled="
											!!item.posa_is_offer ||
											!!item.posa_is_replace ||
											!!item.posa_offer_applied ||
											!pos_profile.posa_allow_user_to_edit_rate ||
											!!invoice_doc.is_return
												? true
												: false
										"
									></v-text-field>
								</v-col>
								<!-- Total -->
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Item Total')"
										bg-color="surface"
										hide-details
										:prefix="currencySymbol(pos_profile.currency)"
										:model-value="formatCurrency(item.qty * item.rate || 0.0)"
										@change="[
											updateItemTotal(item, $event),
											resetDiscountOnQtyChange(item),
										]"
										id="total"
										:disabled="
											!pos_profile.custom_allow_user_to_edit_item_total
										"
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										:key="
											'disc-pct-' +
											item.item_code +
											'-' +
											approval_rejection_key
										"
										:model-value="formatFloat(item.discount_percentage)"
										@change="
											(event) => on_discount_percentage_change(item, event)
										"
										density="compact"
										variant="outlined"
										color="primary"
										label="Discount Percentage"
										bg-color="surface"
										hide-details
										:rules="[isNumber]"
										suffix="%"
										:disabled="
											!!item.posa_is_offer ||
											!!item.posa_is_replace ||
											item.posa_offer_applied ||
											!pos_profile.posa_allow_user_to_edit_item_discount ||
											!!invoice_doc.is_return
										"
										id="discount_percentage"
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										:key="
											'disc-amt-' +
											item.item_code +
											'-' +
											approval_rejection_key
										"
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Discount Amount')"
										bg-color="surface"
										hide-details
										:model-value="formatCurrency(item.discount_amount)"
										:rules="[isNumber]"
										@change="on_discount_amount_change(item, $event)"
										:prefix="currencySymbol(pos_profile.currency)"
										id="discount_amount"
										:disabled="
											!!item.posa_is_offer ||
											!!item.posa_is_replace ||
											!!item.posa_offer_applied ||
											!pos_profile.posa_allow_user_to_edit_item_discount ||
											!!invoice_doc.is_return
												? true
												: false
										"
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Price list Rate')"
										bg-color="surface"
										hide-details
										:model-value="formatCurrency(item.price_list_rate)"
										readonly
										:prefix="currencySymbol(pos_profile.currency)"
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Available QTY')"
										bg-color="surface"
										hide-details
										:model-value="formatFloat(item.actual_qty)"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Group')"
										bg-color="surface"
										hide-details
										v-model="item.item_group"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Stock QTY')"
										bg-color="surface"
										hide-details
										:model-value="formatFloat(item.stock_qty)"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="4">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Stock UOM')"
										bg-color="surface"
										hide-details
										v-model="item.stock_uom"
										readonly
									></v-text-field>
								</v-col>
								<v-col align="center" cols="4" v-if="item.posa_offer_applied">
									<v-checkbox
										density="default"
										:label="__('Offer Applied')"
										v-model="item.posa_offer_applied"
										readonly
										hide-details
										class="shrink mr-2 mt-0"
									></v-checkbox>
								</v-col>
									<v-col cols="4" v-if="item.has_serial_no == 1 || item.serial_no">
										<v-text-field
											density="compact"
											variant="outlined"
											color="primary"
											:label="__('Serial No QTY')"
											bg-color="surface"
											hide-details
											v-model="item.serial_no_selected_count"
											type="number"
											readonly
										></v-text-field>
									</v-col>
									<v-col cols="12" v-if="item.has_serial_no == 1 || item.serial_no">
										<v-combobox
											v-if="pos_profile.posa_auto_stock_reconcile == 1"
											v-model="item.serial_no_selected"
											:items="item.serial_no_data"
											item-title="serial_no"
											item-value="serial_no"
											variant="outlined"
											density="compact"
											chips
											color="primary"
											small-chips
											:label="__('Serial No')"
											multiple
											@update:modelValue="set_serial_no(item, $event)"
										></v-combobox>

										<v-autocomplete
											v-else
											v-model="item.serial_no_selected"
											:items="item.serial_no_data"
											item-title="serial_no"
											item-value="serial_no"
											variant="outlined"
											density="compact"
											chips
											color="primary"
											small-chips
											:label="__('Serial No')"
											multiple
											@update:modelValue="set_serial_no(item, $event)"
										></v-autocomplete>
									</v-col>
								<v-col cols="4" v-if="item.has_batch_no == 1 || item.batch_no">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Batch No. Available QTY')"
										bg-color="surface"
										hide-details
										:model-value="formatFloat(item.actual_batch_qty)"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="4" v-if="item.has_batch_no == 1 || item.batch_no">
									<v-text-field
										density="compact"
										variant="outlined"
										color="primary"
										:label="__('Batch No Expiry Date')"
										bg-color="surface"
										hide-details
										v-model="item.batch_no_expiry_date"
										readonly
									></v-text-field>
								</v-col>
								<v-col cols="8" v-if="item.has_batch_no == 1 || item.batch_no">
									<v-combobox
										v-if="pos_profile.posa_auto_stock_reconcile"
										v-model="item.batch_no"
										:items="item.batch_no_data"
										item-title="batch_no"
										item-value="batch_no"
										variant="outlined"
										density="compact"
										color="primary"
										:label="__('Batch No')"
										@update:model-value="set_batch_qty(item, $event)"
									>
										<template v-slot:item="{ props, item }">
											<v-list-item v-bind="props" :title="null" :subtitle="null">
												<v-list-item-title>
													{{ item.raw.batch_no }}
												</v-list-item-title>
												<v-list-item-subtitle>
													Available Qty: {{ item.raw.batch_qty }} - Expiry Date:
													{{ item.raw.expiry_date }}
												</v-list-item-subtitle>
											</v-list-item>
										</template>
									</v-combobox>

									<v-autocomplete
										v-else
										v-model="item.batch_no"
										:items="item.batch_no_data"
										item-title="batch_no"
										item-value="batch_no"
										variant="outlined"
										density="compact"
										color="primary"
										:label="__('Batch No')"
										@update:model-value="set_batch_qty(item, $event)"
									>
										<template v-slot:item="{ props, item }">
											<v-list-item v-bind="props" :title="null" :subtitle="null">
												<v-list-item-title>
													{{ item.raw.batch_no }}
												</v-list-item-title>
												<v-list-item-subtitle>
													Available Qty: {{ item.raw.batch_qty }} - Expiry Date:
													{{ item.raw.expiry_date }}
												</v-list-item-subtitle>
											</v-list-item>
										</template>
									</v-autocomplete>
								</v-col>
								<v-col
									cols="4"
									v-if="
										pos_profile.posa_allow_sales_order &&
										invoiceType == 'Order'
									"
								>
									<v-menu
										ref="item_delivery_date"
										v-model="item.item_delivery_date"
										:close-on-content-click="false"
										v-model:return-value="item.posa_delivery_date"
										transition="scale-transition"
										density="default"
									>
										<template v-slot:activator="{ props }">
											<v-text-field
												v-model="item.posa_delivery_date"
												:label="__('Delivery Date')"
												readonly
												variant="outlined"
												density="compact"
												clearable
												color="primary"
												hide-details
												v-bind="props"
											></v-text-field>
										</template>
										<v-date-picker
											v-model="item.posa_delivery_date"
											no-title
											scrollable
											color="primary"
											:min="datetime.now_date()"
										>
											<v-spacer></v-spacer>
											<v-btn
												variant="text"
												color="primary"
												@click="item.item_delivery_date = false"
											>
												Cancel
											</v-btn>
											<v-btn
												variant="text"
												color="primary"
												@click="[
													$refs.item_delivery_date.save(
														item.posa_delivery_date,
													),
													validate_due_date(item),
												]"
											>
												OK
											</v-btn>
										</v-date-picker>
									</v-menu>
								</v-col>
								<v-col cols="8" v-if="pos_profile.posa_display_additional_notes">
									<v-textarea
										class="pa-0"
										variant="outlined"
										density="compact"
										clearable
										color="primary"
										auto-grow
										rows="1"
										:label="__('Additional Notes')"
										v-model="item.posa_notes"
										:model-value="item.posa_notes"
									></v-textarea>
								</v-col>
								<!-- Sales Person -->
								<v-col>
									<v-autocomplete
										density="compact"
										clearable
										variant="outlined"
										color="primary"
										:label="__('Sales Person')"
										v-model="item.sales_person"
										:items="sales_persons"
										item-title="sales_person_name"
										item-value="name"
										bg-color="surface"
										:no-data-text="__('Sales Person not found')"
										hide-details
										:customFilter="salesPersonFilter"
									>
										<template v-slot:item="{ props, item }">
											<v-list-item v-bind="props">
												<v-list-item-title
													class="text-primary text-subtitle-1"
												>
													<div>{{ item.raw.sales_person_name }}</div>
												</v-list-item-title>
												<v-list-item-subtitle
													v-if="
														item.raw.sales_person_name != item.raw.name
													"
												>
													<div>ID: {{ item.raw.name }}</div>
												</v-list-item-subtitle>
											</v-list-item>
										</template>
									</v-autocomplete>
								</v-col>
							</v-row>
						</td>
					</template>
					<template v-slot:no-data>
						<div class="empty-cart-state">
							<div class="empty-cart-icon-wrapper">
								<v-icon size="72" color="primary">mdi-cart-plus</v-icon>
							</div>
							<h3 class="empty-cart-title">{{ __("No items yet") }}</h3>
							<p class="empty-cart-description">
								{{ __("Select items from the catalog") }}
							</p>
							<div class="empty-cart-hints">
								<span
									><v-icon size="14" color="primary">mdi-magnify</v-icon>
									{{ __("Search") }}</span
								>
								<span
									><v-icon size="14" color="primary">mdi-barcode-scan</v-icon>
									{{ __("Scan") }}</span
								>
								<span
									><v-icon size="14" color="primary">mdi-gesture-tap</v-icon>
									{{ __("Click") }}</span
								>
							</div>
						</div>
					</template>
				</v-data-table>
			</div>
			<div v-if="cartItemCount > 0" class="pos-cart-strip">
				<!-- Removes item lines only; customer and bill stay (Cancel Sale drops the whole bill) -->
				<v-btn
					variant="text"
					size="small"
					class="pos-clear-cart-btn"
					prepend-icon="mdi-trash-can-outline"
					:disabled="delete_blocked"
					@click="on_clear_cart_click"
				>{{ __("Clear Cart") }}</v-btn>
				<div class="pos-cart-strip__totals">
					<span>{{ cartItemCount }} {{ cartItemCount === 1 ? __("Item") : __("Items") }}</span>
					<span class="pos-cart-strip__sep" aria-hidden="true"></span>
					<span>{{ __("Total Qty") }}: {{ formatFloat(total_qty) }}</span>
				</div>
			</div>
		</v-card>
			<v-card
				class="cards mb-0 py-0 pos-invoice-footer pos-footer-section"
				:elevation="0"
			>
				<div class="pos-footer-grid">
					<!-- Field grid as on version_16_dev: Total Qty / Additional Discount / Items Discounts / Total -->
					<div class="pos-totals">
						<v-text-field
							class="pos-foot-field"
							:model-value="formatFloat(total_qty)"
							:label="__('Total Qty')"
							variant="outlined"
							density="compact"
							readonly
							hide-details
						></v-text-field>
						<v-text-field
							v-if="!pos_profile.posa_use_percentage_discount"
							class="pos-foot-field"
							:key="'add-disc-' + approval_rejection_key"
							:model-value="formatCurrency(discount_amount)"
							@change="on_additional_discount_change($event)"
							:rules="[isNumber]"
							:label="__('Additional Discount')"
							ref="discount"
							variant="outlined"
							density="compact"
							hide-details
							color="primary"
							:prefix="currencySymbol(pos_profile.currency)"
							:disabled="
								!pos_profile.posa_allow_user_to_edit_additional_discount ||
								discount_percentage_offer_name
									? true
									: false
							"
						></v-text-field>
						<v-text-field
							v-if="pos_profile.posa_use_percentage_discount"
							class="pos-foot-field"
							v-model="additional_discount_percentage"
							@focus="prev_additional_discount_pct = additional_discount_percentage"
							@change="on_additional_discount_percentage_change"
							@blur="format_discount_input"
							:rules="[isNumber]"
							:label="__('Additional Discount %')"
							ref="percentage_discount"
							variant="outlined"
							density="compact"
							color="primary"
							hide-details
							suffix="%"
							:disabled="
								!pos_profile.posa_allow_user_to_edit_additional_discount ||
								discount_percentage_offer_name
							"
						></v-text-field>
						<v-text-field
							class="pos-foot-field"
							:model-value="formatCurrency(total_items_discount_amount)"
							:prefix="currencySymbol(pos_profile.currency)"
							:label="__('Items Discounts')"
							variant="outlined"
							density="compact"
							readonly
							hide-details
						></v-text-field>
						<!-- Cart subtotal, before any tax added at payment. -->
						<v-text-field
							class="pos-foot-field pos-foot-field--total"
							:model-value="formatCurrency(subtotal)"
							:prefix="currencySymbol(pos_profile.currency)"
							:label="__('Total')"
							variant="outlined"
							density="compact"
							readonly
							hide-details
						></v-text-field>
					</div>

					<div class="pos-actions">
						<div class="pos-actions__grid">
							<v-btn
								variant="flat"
								block
								class="pos-action-btn"
								prepend-icon="mdi-content-save-outline"
								:loading="savingDraft"
								:disabled="savingDraft"
								@click="save_and_clear_invoice"
							>{{ __("Save and Clear") }}</v-btn>
							<v-btn
								variant="flat"
								block
								class="pos-action-btn"
								prepend-icon="mdi-folder-open-outline"
								@click="get_draft_invoices"
							>{{ __("Load Draft sales") }}</v-btn>
							<v-btn
								v-if="pos_profile.custom_allow_select_sales_order === 1"
								variant="flat"
								block
								class="pos-action-btn"
								prepend-icon="mdi-clipboard-list-outline"
								@click="get_draft_orders"
							>{{ __("Select S.O") }}</v-btn>
							<v-btn
								variant="flat"
								block
								class="pos-action-btn pos-action-btn--danger"
								prepend-icon="mdi-close-circle-outline"
								@click="on_cancel_sale_click"
							>{{ __("Cancel Sale") }}</v-btn>
							<v-btn
								v-if="pos_profile.posa_allow_return == 1"
								variant="flat"
								block
								class="pos-action-btn"
								:class="{ 'disable-events': !pos_profile.posa_allow_return }"
								prepend-icon="mdi-undo-variant"
								@click="on_open_returns"
							>{{ __("Sales Return") }}</v-btn>
							<v-btn
								v-if="pos_profile.posa_allow_print_draft_invoices"
								variant="flat"
								block
								class="pos-action-btn"
								prepend-icon="mdi-printer-outline"
								:loading="printingDraft"
								:disabled="printingDraft"
								@click="print_draft_invoice"
							>{{ __("Print Draft") }}</v-btn>
						</div>

						<!--
							Pay. Disabled while a payment is being prepared and on an empty cart
							(show_payment still checks both, so this is only the visible state).
							No amount in the label: the cart Total is before tax, which is only
							added at payment.
						-->
						<v-btn
							block
							variant="flat"
							class="pos-pay-btn"
							:loading="processingPayment"
							:disabled="processingPayment || cartIsEmpty"
							@click="show_payment"
						>
							<v-icon start size="22">mdi-credit-card-outline</v-icon>
							<span class="pos-pay-btn__label">{{ __("PAY") }}</span>
						</v-btn>
					</div>
				</div>
			</v-card>
	</div>
</template>

<script>
import { call, unwrapStale } from "@/utils/call";
import { TAX_CONFIG_CACHE_KEY_PREFIX, PRINT_CONFIG_CACHE_KEY_PREFIX } from "@/utils/call-registry";
import format from "@/utils/format";
import hardwareUtils from "@/utils/hardwareUtils";
import ItemImage from "./ItemImage.vue";
import Customer from "./Customer.vue";
import ApprovalDialog from "./ApprovalDialog.vue";
import { toast } from "vue3-toastify";
import { datetime } from "@/utils/datetime";
import connectivity from "@/offline/connectivity";
import { computeOfflineTax } from "@/offline/tax";
import { readDeviceId } from "@/offline/outbox";
import { ensureDeviceKey } from "@/offline/device-keys";
import { acquireTillLock } from "@/offline/till-lock";
import {
	applyClaim,
	currentNumber,
	forgetTerminal,
	isCurrentNumber,
	TerminalDateError,
	TerminalNotReadyError,
} from "@/offline/terminal-number";

import busListeners from "@/utils/busListeners";
import { loadSalesPersons, readStoredSalesPersons } from "@/utils/salesPersons";

// The storage-persistence check runs once per page load, not on every profile refresh.
let persistChecked = false;

export default {
	mixins: [format, hardwareUtils, busListeners],
	data() {
		return {
			datetime, // used by the date pickers' min/max in the template
			//
			// Transient until register_pos_profile lands and sets the real value.
			inclusive_tax: false,
			// Cached tax config + last offline tax estimate (see @/offline/tax).
			offline_tax_config: null,
			offline_tax_supported: true,
			// Cached printer/template/formatting config for offline receipts
			// (see @/offline/print). Primed the same way as offline_tax_config.
			offline_print_config: null,
			// In-flight claim_terminal (never rejects); Pay waits for it on a new till.
			terminalClaim: null,
			sales_persons: [],
			//
			pos_profile: "",
			pos_opening_shift: "",
			stock_settings: "",
			invoice_doc: "",
			return_doc: "",
			// Percentage form of the original sale's Additional Discount. null
			// outside return mode; see recompute_return_discount().
			return_discount_percentage: null,
			customer: "",
			// Set when the cart's customer was offline-created. Forwarded onto
			// the invoice doc as `customer_offline_id`; server resolves to the
			// real customer name when the customer outbox row syncs.
			customer_offline_id: null,
			customer_info: "",
			// H4: true while the cashier has queued an offline closing for the
			// current shift but it hasn't synced yet. Locks add_item +
			// show_payment so new sales don't slip into a shift whose
			// strict-closure parent_offline_ids list was already snapshotted.
			shiftClosingPending: false,
			// Lifecycle UUID of the shift `shiftClosingPending` refers to.
			// Without it a `shift_closing_complete` for shift A would clear a
			// lock that shift B put up — chained offline shifts are supported,
			// so the two can be in flight at the same time.
			closingPendingShiftId: null,
			discount_amount: 0,
			additional_discount_percentage: 0,
			total_tax: 0,
			items: [],
			posOffers: [],
			posa_offers: [],
			posa_coupons: [],
			allItems: [],
			discount_percentage_offer_name: null,
			invoiceTypes: ["Invoice", "Order"],
			invoiceType: "Invoice",
			itemsPerPage: 1000,
			expanded: [],
			cartWidth: 0,
			singleExpand: true,
			cancel_dialog: false,
			clear_cart_dialog: false,
			clearingCart: false,
			float_precision: 2,
			currency_precision: 2,
			new_line: false,
			delivery_charges: [],
			delivery_charges_rate: 0,
			selected_delivery_charge: "",
			invoice_posting_date: false,
			raw_posting_date: new Date(),
			posting_date: datetime.now_date(),
			savingDraft: false,
			processingPayment: false,
			cancellingInvoice: false,
			printingDraft: false,
			// Approval workflow state
			approval_config: null,
			approval_dialog: {
				show: false,
				action_type: "",
				action_config: null,
				item_code: null,
				item_name: null,
				posa_row_id: null,
				original_value: null,
				requested_value: null,
				value_field_label: null,
			},
			approval_resolve: null,
			// Each entry: { request_name, action_type, posa_row_id }
			// posa_row_id is null for invoice-level actions (Void, Return, Additional Discount).
			approved_requests_context: [],
			approval_rejection_key: 0,
			prev_additional_discount_pct: 0,
			items_headers: [
				{
					title: __("Name"),
					align: "start",
					sortable: true,
					key: "item_name",
					width: "240px",
				},
				{ title: __("QTY"), key: "qty", align: "center", width: "190px" },
				{ title: __("UOM"), key: "uom", align: "center", width: "70px" },
				{ title: __("Rate"), key: "rate", align: "end", width: "130px" },
				{ title: __("Discount"), key: "discount_percentage", align: "center", width: "80px", sortable: false },
				{
					title: __("Amount"),
					key: "amount",
					align: "end",
					width: "130px",
				},
				{
					title: __("Offer?"),
					key: "posa_is_offer",
					align: "center",
					width: "70px",
				},
				{
					title: __("Actions"),
					key: "actions",
					align: "center",
					sortable: false,
					width: "90px",
				},
			],
			deleted_items: [],
		};
	},

	components: {
		ItemImage,
		Customer,
		ApprovalDialog,
	},

	computed: {
		/** The Offer? column only matters when the cart holds an offer or replacement row. */
		cart_headers() {
			const w = this.cartWidth;
			return this.items_headers
				// Offer rows are flagged with a tag on the item name instead of a column.
				.filter((h) => h.key !== "posa_is_offer")
				// Narrow cart pane: UOM and Discount move to the edit panel only.
				.filter((h) => !(w && w < 900 && (h.key === "uom" || h.key === "discount_percentage")))
				.map((h) =>
					w && w < 640 && h.key === "item_name"
						? { ...h, width: "170px" }
						: w && w < 640 && h.key === "qty"
							? { ...h, width: "170px" }
							: h,
				);
		},
		cartItemCount() {
			return this.items.filter((item) => !item.posa_deleted).length;
		},
		cartIsEmpty() {
			return this.cartItemCount === 0;
		},
		/** item_code -> quantity in the cart; the catalog shows it as an added badge. */
		cartQtyByCode() {
			const byCode = {};
			for (const item of this.items) {
				if (item.posa_deleted) continue;
				byCode[item.item_code] = (byCode[item.item_code] || 0) + Math.abs(flt(item.qty));
			}
			return byCode;
		},
		delete_blocked() {
			return (
				this.approval_config?.actions?.find(
					(a) => a.action_type === "Delete Item",
				)?.approval_mode === "Blocked"
			);
		},
		// converts floating number with precision
		grandTotal() {
			return this.items.reduce((total, item) => {
				return flt(total + item.qty * item.rate, this.currency_precision);
			}, 0);
		},
		//
		total_qty() {
			this.close_payments();
			let qty = 0;
			this.items.forEach((item) => {
				qty += flt(item.qty);
			});
			return this.flt(qty, this.float_precision);
		},
		Total() {
			let sum = 0;
			this.items.forEach((item) => {
				sum += flt(item.qty) * flt(item.rate);
			});
			sum += this.delivery_charges_rate;
			return this.flt(sum, this.currency_precision);
		},
		subtotal() {
			this.close_payments();
			let sum = 0;
			this.items.forEach((item) => {
				sum += flt(item.qty) * flt(item.rate);
			});
			sum -= this.flt(this.discount_amount);
			sum += this.flt(this.delivery_charges_rate);
			return this.flt(sum, this.currency_precision);
		},
		total_items_discount_amount() {
			let sum = 0;
			this.items.forEach((item) => {
				sum += flt(item.qty) * flt(item.discount_amount);
			});
			return this.flt(sum, this.float_precision);
		},
	},

	methods: {
		// total field
		updateItemTotal(item, newTotal) {
			if (!item || item.qty <= 0) return;
			newTotal = newTotal.srcElement.value;
			if (typeof newTotal == "undefined" || newTotal == null || newTotal == "") {
				newTotal = 0;
			}
			const parsedTotal = this.flt(
				this.parseFormattedCurrency(newTotal),
				this.currency_precision,
			);
			item.rate = this.flt(parsedTotal / item.qty, this.currency_precision);

			// Mark the item as modified so it doesn't reset
			item.modified = true;
			item.amount = parsedTotal;
			//this.set(this.items, this.items.indexOf(item), item);
		},
		formatPostingDate(date) {
			const d = new Date(date);
			if (isNaN(d)) return "";

			const year = d.getFullYear();
			const month = String(d.getMonth() + 1).padStart(2, "0");
			const day = String(d.getDate()).padStart(2, "0");

			return `${year}-${month}-${day}`;
		},
		onPostingDateChange(date) {
			this.posting_date = this.formatPostingDate(date);
			this.raw_posting_date = date;
			this.invoice_posting_date = false;
		},
		format_discount_input() {
			if (!isNaN(this.additional_discount_percentage)) {
				this.additional_discount_percentage = this.formatFloat(
					this.additional_discount_percentage,
					2,
				);
			}
		},

		handleDiscountPercentageChange(item, event) {
			let value = event.target.value;
			if (!value || isNaN(value)) {
				value = 0;
			}
			const newValue =
				this.flt(this.parseFormattedCurrency(value), this.currency_precision) || 0;
			item.discount_percentage = newValue;

			const syntheticEvent = {
				target: {
					id: "discount_percentage",
					_value: newValue.toString(),
				},
				srcElement: {
					_value: newValue.toString(),
				},
			};
			this.calc_prices(item, syntheticEvent, syntheticEvent);
		},

		formatFloat(value, precision) {
			const format = get_number_format(this.pos_profile.currency);
			return format_number(value, format, precision || this.float_precision || 2);
		},

		parseFormattedCurrency(value) {
			return parseFloat(value.toString().replace(/[^\d.-]/g, ""));
		},

		preserveItemState({ item, value }) {
			// Find the existing item in the list and keep the modified values
			const index = this.items.findIndex((i) => i.posa_row_id === item.posa_row_id);
			if (index !== -1) {
				this.items[index].rate = item.rate;
				this.items[index].amount = item.amount;
				this.items[index].rate = item.rate;
				// this.set(this.items, index, { ...this.items[index], rate: item.rate, amount: item.amount });
			}
		},
		// Sales Person
		async get_sales_person_names() {
			const vm = this;
			const persist = !!vm.pos_profile.posa_local_storage;
			if (persist) {
				const stored = readStoredSalesPersons();
				if (stored) vm.sales_persons = stored;
			}
			try {
				const r = await loadSalesPersons({ persist });
				if (r) vm.sales_persons = r;
			} catch {
				/* offline or network error — local cache already loaded above */
			}
		},

		salesPersonFilter(item, queryText, itemText) {
			const textOne = item.sales_person_name ? item.sales_person_name.toLowerCase() : "";
			const textTwo = item.name.toLowerCase();
			const searchText = queryText.toLowerCase();

			return textOne.indexOf(searchText) > -1 || textTwo.indexOf(searchText) > -1;
		},

		updateSalesTeam() {
			if (!this.invoice_doc || typeof this.invoice_doc !== "object") return;
			const salesTeamMap = new Map();
			let totalAmount = 0;

			// Calculate total amount and aggregate by sales person
			this.items.forEach((item) => {
				if (item.sales_person) {
					const amount = item.qty * item.rate;
					totalAmount += amount;
					const current = salesTeamMap.get(item.sales_person) || 0;
					salesTeamMap.set(item.sales_person, current + amount);
				}
			});

			// Convert map to sales_team array with allocated percentages
			const sales_team = [];
			salesTeamMap.forEach((amount, salesPerson) => {
				const percentage = totalAmount > 0 ? (amount / totalAmount) * 100 : 0;
				sales_team.push({
					sales_person: salesPerson,
					allocated_percentage: percentage,
				});
			});

			this.invoice_doc.sales_team = sales_team;
		},

		remove_item(item) {
			if (!this.deleted_items) {
				this.deleted_items = [];
			}
			let existing = this.deleted_items.find((d) => d.item_code === item.item_code);
			if (existing) {
				existing.qty += item.qty;
				existing.amount = existing.qty * existing.rate;
			} else {
				this.deleted_items.push({
					item_code: item.item_code,
					item_name: item.item_name,
					qty: item.qty,
					rate: item.rate,
					amount: item.qty * item.rate,
				});
			}
			// remove item from cart
			this.items = this.items.filter((el) => el.posa_row_id !== item.posa_row_id);
			if (this.items.length === 0) {
				this.eventBus.emit("cart_emptied");
			}
			this.$forceUpdate();
		},

		// ─── Approval Workflow ───────────────────────────────────────────────────

		async load_approval_config() {
			if (!this.pos_profile?.name) return;
			try {
				const r = await call("pospire.pospire.api.approval.get_approval_config", {
					pos_profile: this.pos_profile.name,
				});
				this.approval_config = r || null;
			} catch {
				this.approval_config = null;
			}
		},

		async approvalGuard(
			action_type,
			{
				item = null,
				originalValue = null,
				requestedValue = null,
				valueFieldLabel = null,
			} = {},
		) {
			if (!this.approval_config?.enabled) return true;
			const action = this.approval_config.actions?.find(
				(a) => a.action_type === action_type,
			);
			if (!action) return true;
			if (action.approval_mode === "Not Required") return true;
			if (action.approval_mode === "Blocked") {
				toast.error(__("{0} is not permitted on this POS profile.", [action_type]));
				return false;
			}
			// approval_mode === "Required" — evaluate condition, then show dialog

			if (action.condition_js) {
				try {
					const required = new Function(
						"doc",
						"action_ctx",
						`return (${action.condition_js})`,
					)(
						{ ...this.invoice_doc, items: this.items },
						{ item, original_value: originalValue, requested_value: requestedValue },
					);
					if (!required) return true;
				} catch {
					// fail-safe: require approval on condition error
				}
			}

			// Evict any prior approval for the same row + action (e.g. cashier edits
			// rate twice on the same row — only the latest approval should be kept).
			const posa_row_id = item?.posa_row_id || null;
			if (posa_row_id) {
				await this.evict_row_approvals(posa_row_id, action_type);
			}

			return new Promise((resolve) => {
				this.approval_dialog = {
					show: true,
					action_type,
					action_config: action,
					item_code: item?.item_code || null,
					item_name: item?.item_name || null,
					posa_row_id,
					original_value: originalValue,
					requested_value: requestedValue,
					value_field_label: valueFieldLabel,
				};
				this.approval_resolve = resolve;
			});
		},

		on_approval_approved(request_name) {
			this.approval_dialog.show = false;
			if (request_name) {
				this.approved_requests_context.push({
					request_name,
					action_type: this.approval_dialog.action_type,
					posa_row_id: this.approval_dialog.posa_row_id || null,
				});
			}
			if (this.approval_resolve) {
				this.approval_resolve(true);
				this.approval_resolve = null;
			}
		},

		on_approval_rejected() {
			this.approval_dialog.show = false;
			if (this.approval_resolve) {
				this.approval_resolve(false);
				this.approval_resolve = null;
			}
			// Increment key to force Vuetify inputs to remount from current data,
			// discarding whatever the cashier typed before approval was requested.
			this.approval_rejection_key++;
		},

		// ─── Approval-guarded action handlers ────────────────────────────────────

		async on_rate_change(item, event) {
			const raw = typeof event === "object" ? (event?.target?.value ?? "0") : (event ?? "0");
			const newRate = this.flt(
				this.parseFormattedCurrency(String(raw)),
				this.currency_precision,
			);
			const approved = await this.approvalGuard("Edit Rate", {
				item,
				originalValue: item.rate,
				requestedValue: newRate,
				valueFieldLabel: __("Rate"),
			});
			if (!approved) return;
			this.setFormatedCurrency(item, "rate", null, false, raw);
			const rateEvent = {
				target: { id: "rate", value: raw },
				srcElement: { _value: String(newRate) },
			};
			this.calc_prices(item, rateEvent, rateEvent);
		},

		async on_rate_change_grid(item, event) {
			const raw = typeof event === "object" ? (event?.target?.value ?? "0") : (event ?? "0");
			const newRate = this.flt(
				this.parseFormattedCurrency(String(raw)),
				this.currency_precision,
			);
			const approved = await this.approvalGuard("Edit Rate", {
				item,
				originalValue: item.rate,
				requestedValue: newRate,
				valueFieldLabel: __("Rate"),
			});
			if (!approved) return;
			this.setFormatedCurrency(item, "rate", null, false, raw);
			const rateEvent = {
				target: { id: "gridRate", value: raw },
				srcElement: { _value: String(newRate) },
			};
			this.calc_prices(item, rateEvent, rateEvent);
		},

		async on_discount_percentage_change(item, event) {
			const value = event?.target?.value || "0";
			const newValue =
				this.flt(this.parseFormattedCurrency(value), this.currency_precision) || 0;
			const approved = await this.approvalGuard("Edit Item Discount", {
				item,
				originalValue: item.discount_percentage,
				requestedValue: newValue,
				valueFieldLabel: __("Discount %"),
			});
			if (!approved) return;
			this.handleDiscountPercentageChange(item, event);
		},

		async on_discount_amount_change(item, event) {
			const raw = typeof event === "object" ? (event?.target?.value ?? "0") : (event ?? "0");
			const newValue = this.flt(
				this.parseFormattedCurrency(String(raw)),
				this.currency_precision,
			);
			const approved = await this.approvalGuard("Edit Item Discount", {
				item,
				originalValue: item.discount_amount,
				requestedValue: newValue,
				valueFieldLabel: __("Discount Amount"),
			});
			if (!approved) return;
			this.setFormatedCurrency(item, "discount_amount", null, true, raw);
			if (this.pos_profile.custom_allow_user_to_edit_item_total) {
				this.applyCustomDiscount(item, newValue);
			} else {
				const discountEvent = {
					target: { id: "discount_amount", value: raw },
					srcElement: { _value: String(newValue) },
				};
				this.calc_prices(item, discountEvent, discountEvent);
			}
		},

		async on_additional_discount_change(event) {
			const raw = typeof event === "object" ? (event?.target?.value ?? "0") : (event ?? "0");
			const newValue = this.flt(
				this.parseFormattedCurrency(String(raw)),
				this.currency_precision,
			);
			const approved = await this.approvalGuard("Edit Additional Discount", {
				originalValue: this.discount_amount,
				requestedValue: newValue,
				valueFieldLabel: __("Additional Discount"),
			});
			if (!approved) return;
			this.setFormatedCurrency(this.discount_amount, "discount_amount", null, false, raw);
		},

		async on_additional_discount_percentage_change() {
			const newValue = this.additional_discount_percentage;
			const approved = await this.approvalGuard("Edit Additional Discount", {
				originalValue: this.prev_additional_discount_pct,
				requestedValue: newValue,
				valueFieldLabel: __("Additional Discount %"),
			});
			if (!approved) {
				this.additional_discount_percentage = this.prev_additional_discount_pct;
				return;
			}
			this.update_discount_umount();
		},

		async on_clear_cart_click() {
			// One "Delete Item" approval covers every line, same action as the row delete button.
			const approved = await this.approvalGuard("Delete Item", {
				originalValue: this.total_qty,
				requestedValue: 0,
				valueFieldLabel: __("Qty"),
			});
			if (approved) this.clear_cart_dialog = true;
		},

		// Empty the item lines only. Each row goes through remove_item so it is
		// still recorded in deleted_items (custom_deleted_pos_items audit).
		async clear_cart() {
			if (this.clearingCart) return;
			this.clearingCart = true;
			try {
				for (const item of [...this.items]) {
					await this.evict_row_approvals(item.posa_row_id);
					this.remove_item(item);
				}
				this.posa_offers = [];
				this.expanded = [];
				this.clear_cart_dialog = false;
			} finally {
				this.clearingCart = false;
			}
		},

		async on_cancel_sale_click() {
			const approved = await this.approvalGuard("Void Invoice");
			if (approved) this.cancel_dialog = true;
		},

		async on_open_returns() {
			const approved = await this.approvalGuard("Sales Return");
			if (approved) this.open_returns();
		},

		async on_remove_item(item) {
			const approved = await this.approvalGuard("Delete Item", {
				item,
				originalValue: item.qty,
				requestedValue: 0,
				valueFieldLabel: __("Qty"),
			});
			if (!approved) return;
			// Cancel any row-level approvals tied to this row — the row is gone,
			// so those approvals are now stale and must not carry forward.
			await this.evict_row_approvals(item.posa_row_id);
			this.remove_item(item);
		},

		// Cancel all approved_requests_context entries for a given row (and
		// optionally a specific action_type). Approved requests are only
		// cancelled if still Pending; already-Approved ones are simply removed
		// from context so they are not submitted with the invoice.
		async evict_row_approvals(posa_row_id, action_type = null) {
			if (!posa_row_id) return;
			const stale = this.approved_requests_context.filter(
				(r) =>
					r.posa_row_id === posa_row_id &&
					(!action_type || r.action_type === action_type),
			);
			if (!stale.length) return;

			this.approved_requests_context = this.approved_requests_context.filter(
				(r) => !stale.includes(r),
			);

			const pending_names = stale.map((r) => r.request_name);
			// Fire-and-forget — don't block the UI for this cleanup
			call("pospire.pospire.api.approval.bulk_cancel_approval_requests", {
				request_names: JSON.stringify(pending_names),
			}).catch(() => {});
		},

		// ─────────────────────────────────────────────────────────────────────────

		/** Track the cart pane width so the table can drop low-priority columns when it is slim. */
		observeCartWidth() {
			const el = this.$el && this.$el.querySelector && this.$el.querySelector(".invoice-cart-section");
			if (!el || typeof ResizeObserver === "undefined") return;
			this.cartResizeObserver = new ResizeObserver((entries) => {
				this.cartWidth = Math.round(entries[0].contentRect.width);
			});
			this.cartResizeObserver.observe(el);
		},
		/** Pencil in the cart row: open or close the full edit panel for this row. */
		toggle_row_edit(item) {
			const id = item.posa_row_id;
			const i = this.expanded.indexOf(id);
			if (i >= 0) {
				this.expanded.splice(i, 1);
			} else {
				this.expanded.push(id);
			}
		},
		async add_one(item) {
			if (this.invoice_doc.is_return) {
				// For returns: "+" increases return qty (more negative)
				item.qty--;
			} else {
				item.qty++;
			}
			if (item.qty == 0) {
				item.qty = this.invoice_doc.is_return ? 1 : -1; // restore before approval check
				await this.on_remove_item(item);
				return;
			}
			this.calc_stock_qty(item, item.qty);
			item.amount = item.qty * item.rate;
			this.$forceUpdate();
		},
		async subtract_one(item) {
			if (this.invoice_doc.is_return) {
				// For returns: "-" decreases return qty (less negative, closer to 0)
				item.qty++;
			} else {
				// Guard: if qty is already 0 or negative (manually typed), treat as removal
				if (item.qty <= 0) {
					item.qty = 1; // restore before approval check
					await this.on_remove_item(item);
					return;
				}
				item.qty--;
			}
			if (item.qty == 0) {
				item.qty = this.invoice_doc.is_return ? -1 : 1; // restore before approval check
				await this.on_remove_item(item);
				return;
			}
			this.calc_stock_qty(item, item.qty);
			item.amount = item.qty * item.rate;
			this.$forceUpdate();
		},

		add_item(item) {
			// remove from deleted list if re-added
			if (this.deleted_items) {
				this.deleted_items = this.deleted_items.filter(
					(d) => d.item_code !== item.item_code,
				);
			}
			// Restrict adding new items during return flow
			if (this.invoice_doc.is_return) {
				toast.error(__("Cannot add items in return mode"));
				return;
			}

			if (!item.uom) {
				item.uom = item.stock_uom;
			}
			let index = -1;
			let deletedIndex = -1;
			if (!this.new_line) {
				index = this.items.findIndex(
					(el) =>
						el.item_code === item.item_code &&
						el.uom === item.uom &&
						!el.posa_is_offer &&
						!el.posa_is_replace &&
						el.batch_no === item.batch_no &&
						!el.posa_deleted,
				);
				deletedIndex = this.items.findIndex(
					(el) =>
						el.item_code === item.item_code &&
						el.uom === item.uom &&
						!el.posa_is_offer &&
						!el.posa_is_replace &&
						el.batch_no === item.batch_no &&
						el.posa_deleted,
				);
			}
			// If the item was previously deleted, restore it
			if (deletedIndex !== -1) {
				const deletedItem = this.items[deletedIndex];
				deletedItem.posa_deleted = false;
				deletedItem.qty = 1;
				deletedItem.rate = deletedItem.price_list_rate || deletedItem.rate;
				deletedItem.amount = deletedItem.qty * deletedItem.rate;
				this.calc_stock_qty(deletedItem, deletedItem.qty);
				this.$forceUpdate();
				return;
			}
			if (index === -1 || this.new_line) {
				const new_item = this.get_new_item(item);
				if (item.has_serial_no && item.to_set_serial_no) {
					new_item.serial_no_selected = [];
					new_item.serial_no_selected.push(item.to_set_serial_no);
					item.to_set_serial_no = null;
				}
				if (item.has_batch_no && item.to_set_batch_no) {
					new_item.batch_no = item.to_set_batch_no;
					item.to_set_batch_no = null;
					item.batch_no = null;
					this.set_batch_qty(new_item, new_item.batch_no, false);
				}
				this.items.unshift(new_item);
				this.update_item_detail(new_item);
			} else {
				const cur_item = this.items[index];
				this.update_items_details([cur_item]);
				if (item.has_serial_no && item.to_set_serial_no) {
					if (cur_item.serial_no_selected.includes(item.to_set_serial_no)) {
						toast.warn(
							__(`This Serial Number {0} has already been added!`, [
								item.to_set_serial_no,
							]),
						);
						item.to_set_serial_no = null;
						return;
					}
					cur_item.serial_no_selected.push(item.to_set_serial_no);
					item.to_set_serial_no = null;
				}
				if (!cur_item.has_batch_no) {
					cur_item.qty += item.qty || 1;
					this.calc_stock_qty(cur_item, cur_item.qty);
				} else {
					if (
						(cur_item.stock_qty < cur_item.actual_batch_qty &&
							cur_item.batch_no == item.batch_no) ||
						!cur_item.batch_no
					) {
						cur_item.qty += item.qty || 1;
						this.calc_stock_qty(cur_item, cur_item.qty);
					} else {
						const new_item = this.get_new_item(cur_item);
						new_item.batch_no = item.batch_no || item.to_set_batch_no;
						new_item.batch_no_expiry_date = "";
						new_item.actual_batch_qty = "";
						new_item.qty = item.qty || 1;
						if (new_item.batch_no) {
							this.set_batch_qty(new_item, new_item.batch_no, false);
							item.to_set_batch_no = null;
							item.batch_no = null;
						}
						this.items.unshift(new_item);
					}
				}
				this.set_serial_no(cur_item);
			}
			this.$forceUpdate();
		},

		get_new_item(item) {
			const new_item = { ...item };
			if (!item.qty) {
				item.qty = 1;
			}
			if (!item.posa_is_offer) {
				item.posa_is_offer = 0;
			}
			if (!item.posa_is_replace) {
				item.posa_is_replace = "";
			}
			new_item.stock_qty = item.qty;
			new_item.discount_amount = 0;
			new_item.discount_percentage = 0;
			new_item.discount_amount_per_item = 0;
			new_item.price_list_rate = item.rate;
			new_item.qty = item.qty;
			new_item.uom = item.uom ? item.uom : item.stock_uom;
			new_item.actual_batch_qty = "";
			new_item.conversion_factor = 1;
			new_item.posa_offers = JSON.stringify([]);
			new_item.posa_offer_applied = 0;
			new_item.posa_is_offer = item.posa_is_offer;
			new_item.posa_is_replace = item.posa_is_replace || null;
			new_item.is_free_item = 0;
			new_item.posa_notes = "";
			new_item.posa_delivery_date = "";
			new_item.posa_row_id = this.makeid(20);
			if (
				(!this.pos_profile.posa_auto_set_batch && new_item.has_batch_no) ||
				new_item.has_serial_no
			) {
				this.expanded.push(new_item.posa_row_id);
			}
			// Sales Person
			new_item.sales_person = "";
			//
			return new_item;
		},

		clear_invoice({ submitted = false } = {}) {
			if (!submitted) {
				// Cancel any requests that are still Pending (not yet resolved by a
				// manager). Approved requests are left on the server — if this cart
				// was saved as a draft and reloaded, those approvals remain valid.
				const pending_names = this.approved_requests_context.map((r) => r.request_name);
				if (pending_names.length) {
					call("pospire.pospire.api.approval.bulk_cancel_approval_requests", {
						request_names: JSON.stringify(pending_names),
					}).catch(() => {});
				}
			}
			this.approved_requests_context = [];
			this.items = [];
			this.deleted_items = [];
			this.posa_offers = [];
			this.expanded = [];
			this.posa_offers = [];
			this.eventBus.emit("set_pos_coupons", []);
			this.posa_coupons = [];
			this.customer = this.pos_profile.customer;
			// Reset any offline_id from a previously-resolved offline customer.
			// Without this, the next sale would carry a stale offline_id onto
			// its invoice doc and the server would resolve to the wrong customer.
			this.customer_offline_id = null;
			this.invoice_doc = "";
			this.return_doc = "";
			this.return_discount_percentage = null;
			this.discount_amount = 0;
			this.additional_discount_percentage = 0;
			this.delivery_charges_rate = 0;
			this.selected_delivery_charge = "";
			this.eventBus.emit("set_customer_readonly", false);
			this.invoiceType = this.pos_profile.posa_default_sales_order ? "Order" : "Invoice";
			this.invoiceTypes = ["Invoice", "Order"];
		},

		async cancel_invoice() {
			if (this.cancellingInvoice) return;
			this.cancellingInvoice = true;
			try {
				const doc = this.get_invoice_doc();
				this.invoiceType = this.pos_profile.posa_default_sales_order ? "Order" : "Invoice";
				this.invoiceTypes = ["Invoice", "Order"];
				this.posting_date = datetime.nowdate();
				if (doc.name && this.pos_profile.posa_allow_delete) {
					const r = await call("pospire.pospire.api.posapp.delete_invoice", {
						invoice: doc.name,
					});
					if (r) {
						toast.warn(r);
					}
				}
				this.clear_invoice();
				this.eventBus.emit("cart_emptied");
				this.cancel_dialog = false;
			} finally {
				this.cancellingInvoice = false;
			}
		},

		async load_invoice(data = {}) {
			// Offline draft: strip the provisional name so update_invoice doesn't
			// try to PUT a doc that has never existed on the server. Remove it
			// from the local store — it's been loaded into the cart now.
			if (typeof data.name === "string" && data.name.startsWith("OFFLINE-DRAFT-")) {
				this.removeLocalOfflineDraft(data.name);
				data = { ...data, name: "" };
			}

			// clear_invoice cancels any Pending approvals from the previous cart.
			// We pass submitted=false so orphaned Pending requests are cancelled.
			this.clear_invoice();
			if (data.is_return) {
				this.eventBus.emit("set_customer_readonly", true);
				this.invoiceType = "Return";
				this.invoiceTypes = ["Return"];
			}
			this.invoice_doc = data;
			this.items = data.items;
			this.update_items_details(this.items);
			this.posa_offers = data.posa_offers || [];
			this.items.forEach((item) => {
				if (!item.posa_row_id) {
					item.posa_row_id = this.makeid(20);
				}
				if (item.batch_no) {
					this.set_batch_qty(item, item.batch_no);
				}
			});
			this.customer = data.customer;
			this.posting_date = data.posting_date || datetime.nowdate();
			this.discount_amount = data.discount_amount;
			this.additional_discount_percentage = data.additional_discount_percentage;
			this.items.forEach((item) => {
				if (item.serial_no) {
					item.serial_no_selected = [];
					const serial_list = item.serial_no.split("\n");
					serial_list.forEach((element) => {
						if (element.length) {
							item.serial_no_selected.push(element);
						}
					});
					item.serial_no_selected_count = item.serial_no_selected.length;
				}
			});
			if (data.is_return) {
				// A return's discount is already stored negative, so negating it
				// here would turn it back into an amount the customer owes.
				this.discount_amount = flt(data.discount_amount);
				this.additional_discount_percentage = flt(data.additional_discount_percentage);
				this.return_discount_percentage = this.get_return_discount_percentage(data);
				this.return_doc = data;
			} else {
				this.eventBus.emit("set_pos_coupons", data.posa_coupons);
			}

			// Restore approval context persisted when the draft was saved.
			// This allows already-Approved requests to carry forward to final submit.
			const saved_data = this.parseSubmitData(data.posa_submit_data);
			this.approved_requests_context = saved_data.approved_requests_context || [];
		},
		parseSubmitData(raw) {
			if (!raw) return {};
			if (typeof raw === "object") return raw;
			if (typeof raw !== "string") return {};
			try {
				return JSON.parse(raw);
			} catch {
				return {};
			}
		},
		/**
		 * Save and clear. Same pattern as show_payment(): the flag is claimed
		 * before the first await (the terminal-number check below awaits), and
		 * held until the whole save, including the local draft write, is done.
		 */
		async save_and_clear_invoice() {
			if (this.savingDraft) {
				return null;
			}
			this.savingDraft = true;
			try {
				return await this.run_save_and_clear_invoice();
			} finally {
				this.savingDraft = false;
			}
		},

		async run_save_and_clear_invoice() {
			const doc = this.get_invoice_doc();

			// Terminal-numbered till: hold carts on this till only, without a number,
			// so the held cart takes the next free number when it is paid. An older
			// naming-series server draft is held on the server as before, so it stays
			// the only copy.
			// A numbered draft whose number is used (payment request, or opened from Load Draft)
			// stays on the server: a local copy would be a second sellable cart.
			if (
				this.pos_profile?.pospire_invoice_prefix &&
				(!doc.name || (await isCurrentNumber(this.pos_profile.name, doc.name)))
			) {
				const held = { ...doc };
				// Drop the server name too: the local copy is the only cart to resume.
				delete held.name;
				delete held.pospire_terminal_number;
				return this.saveOfflineDraftAndClear(held, __("Draft saved on this till."));
			}

			// Offline path: persist the cart locally and clear — never call the
			// server. update_invoice's network-error catch shows a "preparing
			// payment" toast which is wrong here; bypassing it entirely avoids
			// that misleading message. Drafts live in localStorage keyed by
			// shift name and are surfaced by get_draft_invoices when offline.
			if (!connectivity.isOnline()) {
				return this.saveOfflineDraftAndClear(doc);
			}

			let old_invoice = null;
			try {
				if (doc.name) {
					old_invoice = await this.update_invoice(doc, {
						fallbackOnNetworkError: false,
					});
				} else {
					if (doc.items.length) {
						old_invoice = await this.update_invoice(doc, {
							fallbackOnNetworkError: false,
						});
					} else {
						toast.error("Nothing to save");
						return null;
					}
				}
			} catch (error) {
				if (this.isLikelyNetworkError(error)) {
					return this.saveOfflineDraftAndClear(doc);
				}
				return null;
			}
			if (!old_invoice) {
				toast.error("Error saving the current invoice");
				return null;
			}
			this.clear_invoice();
			this.eventBus.emit("cart_emptied");
			return old_invoice;
		},

		async new_order(data = {}) {
			let old_invoice = null;
			// Cancel any Pending approvals from the outgoing cart before switching context.
			if (this.approved_requests_context.length) {
				const pending_names = this.approved_requests_context.map((r) => r.request_name);
				call("pospire.pospire.api.approval.bulk_cancel_approval_requests", {
					request_names: JSON.stringify(pending_names),
				}).catch(() => {});
				this.approved_requests_context = [];
			}
			this.eventBus.emit("set_customer_readonly", false);
			this.expanded = [];
			this.posa_offers = [];
			this.eventBus.emit("set_pos_coupons", []);
			this.posa_coupons = [];
			this.return_doc = "";
			this.return_discount_percentage = null;
			if (!data.name && !data.is_return) {
				this.items = [];
				this.deleted_items = [];
				this.customer = this.pos_profile.customer;
				this.customer_offline_id = null;
				this.invoice_doc = "";
				this.discount_amount = 0;
				this.additional_discount_percentage = 0;
				this.invoiceType = "Invoice";
				this.invoiceTypes = ["Invoice", "Order"];
			} else {
				if (data.is_return) {
					this.eventBus.emit("set_customer_readonly", true);
					this.invoiceType = "Return";
					this.invoiceTypes = ["Return"];
				}
				this.invoice_doc = data;
				this.items = data.items;
				this.update_items_details(this.items);
				this.posa_offers = data.posa_offers || [];
				this.items.forEach((item) => {
					if (!item.posa_row_id) {
						item.posa_row_id = this.makeid(20);
					}
					if (item.batch_no) {
						this.set_batch_qty(item, item.batch_no);
					}
				});
				this.customer = data.customer;
				this.posting_date = data.posting_date || datetime.nowdate();
				this.discount_amount = data.discount_amount;
				this.additional_discount_percentage = data.additional_discount_percentage;
				if (data.is_return) {
					this.return_discount_percentage = this.get_return_discount_percentage(data);
				}
				this.items.forEach((item) => {
					if (item.serial_no) {
						item.serial_no_selected = [];
						const serial_list = item.serial_no.split("\n");
						serial_list.forEach((element) => {
							if (element.length) {
								item.serial_no_selected.push(element);
							}
						});
						item.serial_no_selected_count = item.serial_no_selected.length;
					}
				});
			}
			return old_invoice;
		},

		async load_offline_tax_config() {
			const requestedProfile = this.pos_profile?.name;
			if (!requestedProfile) return;
			// Clear first: on a profile switch the catch below would otherwise
			// leave the PREVIOUS profile's rates installed, and computeOfflineTax
			// would happily price this profile's cart with them.
			this.offline_tax_config = null;
			try {
				// Cached reads return a StaleReadResult wrapper; assigning it raw
				// makes computeOfflineTax dereference an absent
				// `sales_taxes_and_charges` and throw.
				const config = unwrapStale(
					await call({
						method: "pospire.pospire.api.posapp.get_offline_tax_config",
						args: { pos_profile: requestedProfile },
						intent: "read",
						// Per-profile durable key: one slot per POS Profile, so a
						// profile switch can't serve the previous profile's rates.
						cacheKey: TAX_CONFIG_CACHE_KEY_PREFIX + requestedProfile,
					}),
				);
				// A slow response for a profile we've since switched away from
				// must not overwrite the active profile's config.
				if (config && this.pos_profile?.name === requestedProfile) {
					this.offline_tax_config = config;
				}
			} catch {
				// Non-fatal: offline tax falls back to the untaxed subtotal seed.
			}
		},

		/**
		 * Prime the printer/template/formatting config for offline receipts
		 * — mirrors load_offline_tax_config() exactly, including the
		 * clear-first and stale-response guards, for the same reasons.
		 */
		async load_print_config() {
			const requestedProfile = this.pos_profile?.name;
			if (!requestedProfile) return;
			this.offline_print_config = null;
			try {
				const config = unwrapStale(
					await call({
						method: "pospire.pospire.api.hardware_manager.get_offline_print_config",
						args: { pos_profile: requestedProfile },
						intent: "read",
						cacheKey: PRINT_CONFIG_CACHE_KEY_PREFIX + requestedProfile,
					}),
				);
				if (config && this.pos_profile?.name === requestedProfile) {
					this.offline_print_config = config;
				}
			} catch {
				// Non-fatal: printReceipt() surfaces its own error if it ever
				// needs a config that never got cached.
			}
		},

		// Estimate cart tax from the cached config. Always returns the full
		// OfflineTaxResult, including `supported: false` when it can't be
		// computed offline (no config / unsupported charge type) — callers
		// that only care whether it worked read this.offline_tax_supported
		// (kept in sync here) or result.supported directly.
		compute_offline_taxes() {
			const lines = this.items.map((item) => ({
				net: flt(item.qty) * flt(item.rate),
				item_tax_template: item.item_tax_template || null,
			}));
			// Taxable base = item net minus invoice discount (delivery is untaxed).
			const netTotal = this.flt(
				this.subtotal - (this.delivery_charges_rate || 0),
				this.currency_precision,
			);
			const result = computeOfflineTax(lines, this.offline_tax_config, {
				inclusive: this.inclusive_tax,
				netTotal,
				precision: this.currency_precision,
			});
			this.offline_tax_supported = result.supported;
			return result;
		},

		get_invoice_doc() {
			let doc = {};
			if (this.invoice_doc?.name) {
				doc = { ...this.invoice_doc };
			}
			doc.doctype = "Sales Invoice";
			doc.is_pos = 1;
			doc.ignore_pricing_rule = 1;
			doc.company = doc.company || this.pos_profile.company;
			doc.pos_profile = doc.pos_profile || this.pos_profile.name;
			doc.campaign = doc.campaign || this.pos_profile.campaign;
			doc.currency = doc.currency || this.pos_profile.currency;
			doc.update_stock = this.pos_profile.update_stock ? 1 : 0;
			doc.naming_series = doc.naming_series || this.pos_profile.naming_series;
			doc.customer = this.customer;
			// When the customer was offline-created, server-side
			// `_resolve_customer_by_offline_id` rewrites the link to the real
			// name once the customer outbox row syncs. Without this field the
			// invoice payload's `customer` value is the OFFLINE-CUST-... name
			// which the server can't insert as a doc link.
			if (this.customer_offline_id) {
				doc.customer_offline_id = this.customer_offline_id;
			}
			doc.items = this.get_invoice_items();
			// Seed totals locally (update_invoice is bypassed offline) so the
			// cashier collects the right amount. `doc.taxes` stays empty on
			// purpose: the server re-expands taxes on sync and stays authoritative.
			const offlineTax = this.compute_offline_taxes();
			if (offlineTax.supported) {
				const delivery = this.flt(this.delivery_charges_rate || 0, this.currency_precision);
				const grand = this.flt(offlineTax.grand_total + delivery, this.currency_precision);
				doc.total = offlineTax.net_total;
				doc.net_total = offlineTax.net_total;
				doc.total_taxes_and_charges = offlineTax.total_taxes_and_charges;
				doc.grand_total = grand;
				doc.rounded_total = grand;
			} else {
				// Can't compute tax: fall back to untaxed subtotal. show_payment
				// blocks this offline for exclusive tax (would undercharge).
				doc.total = this.subtotal;
				doc.grand_total = this.subtotal;
				doc.rounded_total = this.subtotal;
				doc.net_total = this.subtotal;
			}
			// Print-only: a snapshot of exactly what was computed (and whether
			// it was even supported) at the moment this sale was made, so
			// buildPrintContext() can print the SAME numbers on reprint
			// instead of recomputing from whatever the tax config happens to
			// be by then (e.g. after an admin edits a rate). Popped server-side
			// before insert — see offline.py::submit_invoice — never reaches
			// the real Sales Invoice doc.
			doc.pospire_print_tax_snapshot = offlineTax;
			// Same idea for precision: printing later reads a value fetched at
			// a different time via a different call (System Settings via
			// get_offline_print_config) than this checkout used (bootinfo's
			// sys_defaults). Stamp what was actually used here so the two
			// never disagree on a reprint.
			doc.currency_precision = this.currency_precision;
			// Undefined here poisons Payments.vue's total_payments sum (NaN).
			doc.loyalty_amount = doc.loyalty_amount || 0;
			doc.discount_amount = flt(this.discount_amount);
			doc.additional_discount_percentage = flt(this.additional_discount_percentage);
			doc.custom_delivery_charge_rate = this.delivery_charges_rate || 0;
			doc.posa_pos_opening_shift = this.pos_opening_shift?.name || "";
			// F2: when the current shift was opened offline, the `name` is the
			// provisional `OFFLINE-OPN-...` and the real link is the offline_id.
			// submit_invoice's adapter forwards this as `opening_entry_offline_id`
			// to the server, which resolves to the real shift name on sync via
			// `_resolve_opening_shift`. Without this field the server would
			// either reject (parent_not_ready) or insert with a dangling link.
			if (this.pos_opening_shift?.pos_offline_id) {
				doc.pos_opening_shift_offline_id = this.pos_opening_shift.pos_offline_id;
				// Separate the server reference from the local dependency: the
				// id above always goes to the server, but only a still-queued
				// opening has an outbox row to wait on.
				doc.pos_opening_shift_pending_sync = Boolean(
					this.pos_opening_shift.pospire_pending_sync,
				);
			}
			doc.disable_rounded_total = this.pos_profile.disable_rounded_total ? 1 : 0;
			doc.payments = this.get_payments();
			doc.taxes = [];
			doc.is_return = this.invoice_doc?.is_return || 0;
			doc.return_against = this.invoice_doc?.return_against || "";
			doc.posa_offers = this.posa_offers;
			doc.posa_coupons = this.posa_coupons;
			doc.posa_delivery_charges = this.selected_delivery_charge?.name || "";
			doc.posa_delivery_charges_rate = this.delivery_charges_rate || 0;
			doc.posting_date = this.posting_date;
			doc.inclusive_tax = this.inclusive_tax;
			// Sales Person
			doc.sales_team = this.invoice_doc?.sales_team || [];
			//
			doc.custom_deleted_pos_items = this.deleted_items;
			// Persist approval context so it survives a Save & Close / draft reload.
			// On final submit this is overwritten with the definitive list (see submit path).
			if (this.approved_requests_context.length) {
				doc.posa_submit_data = JSON.stringify({
					approved_requests: this.approved_requests_context.map((r) => r.request_name),
					approved_requests_context: this.approved_requests_context,
				});
			}
			return doc;
		},

		async get_invoice_from_order_doc() {
			let doc = {};
			if (this.invoice_doc.doctype == "Sales Order") {
				const args = { sales_order: this.invoice_doc.name };
				// The server dates the new invoice today.
				const numbered = { posting_date: datetime.nowdate() };
				if (!(await this.attachTerminalNumber(numbered))) {
					return null;
				}
				if (numbered.pospire_terminal_number) {
					args.terminal_number = numbered.pospire_terminal_number;
					args.pos_profile = this.pos_profile.name;
				}
				const r = await call(
					"pospire.pospire.api.posapp.create_sales_invoice_from_order",
					args,
				);
				if (r) {
					doc = r;
				}
			} else {
				doc = this.invoice_doc;
			}
			const Items = [];
			const updatedItemsData = this.get_invoice_items();
			doc.items.forEach((item) => {
				const updatedData = updatedItemsData.find(
					(updatedItem) => updatedItem.item_code === item.item_code,
				);
				if (updatedData) {
					item.item_code = updatedData.item_code;
					item.posa_row_id = updatedData.posa_row_id;
					item.posa_offers = updatedData.posa_offers;
					item.posa_offer_applied = updatedData.posa_offer_applied;
					item.posa_is_offer = updatedData.posa_is_offer;
					item.posa_is_replace = updatedData.posa_is_replace;
					item.is_free_item = updatedData.is_free_item;
					item.qty = flt(updatedData.qty);
					item.rate = flt(updatedData.rate);
					item.uom = updatedData.uom;
					item.amount = flt(updatedData.qty) * flt(updatedData.rate);
					item.conversion_factor = updatedData.conversion_factor;
					item.serial_no = updatedData.serial_no;
					item.discount_percentage = flt(updatedData.discount_percentage);
					item.discount_amount = flt(updatedData.discount_amount);
					item.batch_no = updatedData.batch_no;
					item.posa_notes = updatedData.posa_notes;
					item.posa_delivery_date = updatedData.posa_delivery_date;
					item.price_list_rate = updatedData.price_list_rate;
					Items.push(item);
				}
			});

			doc.items = Items;
			const newItems = [...doc.items];
			const existingItemCodes = new Set(newItems.map((item) => item.item_code));
			updatedItemsData.forEach((updatedItem) => {
				if (!existingItemCodes.has(updatedItem.item_code)) {
					newItems.push(updatedItem);
				}
			});
			doc.items = newItems;
			doc.update_stock = this.pos_profile.update_stock ? 1 : 0;
			doc.is_pos = 1;
			doc.payments = this.get_payments();
			return doc;
		},

		get_invoice_items() {
			const items_list = [];
			this.items.forEach((item) => {
				const new_item = {
					item_code: item.item_code,
					item_name: item.item_name,
					posa_row_id: item.posa_row_id,
					posa_offers: item.posa_offers,
					posa_offer_applied: item.posa_offer_applied,
					posa_is_offer: item.posa_is_offer,
					posa_is_replace: item.posa_is_replace,
					is_free_item: item.is_free_item,
					qty: flt(item.qty),
					rate: flt(item.rate),
					uom: item.uom,
					amount: flt(item.qty) * flt(item.rate),
					conversion_factor: item.conversion_factor,
					serial_no: item.serial_no,
					discount_percentage: flt(item.discount_percentage),
					discount_amount: flt(item.discount_amount),
					batch_no: item.batch_no,
					posa_notes: item.posa_notes,
					posa_delivery_date: item.posa_delivery_date,
					price_list_rate: item.price_list_rate,
					// Forwarded so the server can re-derive item-level taxes on sync.
					item_tax_template: item.item_tax_template || undefined,
					// Sales Person
					custom_sales_person: item.sales_person,
					// Return item references (for sales returns)
					sales_invoice_item: item.sales_invoice_item,
					si_detail: item.si_detail,
					//
				};
				items_list.push(new_item);
			});

			return items_list;
		},

		get_order_items() {
			const items_list = [];
			this.items.forEach((item) => {
				const new_item = {
					item_code: item.item_code,
					posa_row_id: item.posa_row_id,
					posa_offers: item.posa_offers,
					posa_offer_applied: item.posa_offer_applied,
					posa_is_offer: item.posa_is_offer,
					posa_is_replace: item.posa_is_replace,
					is_free_item: item.is_free_item,
					qty: flt(item.qty),
					rate: flt(item.rate),
					uom: item.uom,
					amount: flt(item.qty) * flt(item.rate),
					conversion_factor: item.conversion_factor,
					serial_no: item.serial_no,
					discount_percentage: flt(item.discount_percentage),
					discount_amount: flt(item.discount_amount),
					batch_no: item.batch_no,
					posa_notes: item.posa_notes,
					posa_delivery_date: item.posa_delivery_date,
					price_list_rate: item.price_list_rate,
				};
				items_list.push(new_item);
			});

			return items_list;
		},

		get_payments() {
			const payments = [];
			this.pos_profile.payments.forEach((payment, index) => {
				payments.push({
					// Offline rows skip the server, so seed the child-table idx
					// that Payments.vue's set_full_amount/set_rest_amount key on.
					idx: index + 1,
					amount: 0,
					mode_of_payment: payment.mode_of_payment,
					default: payment.default,
					account: "",
				});
			});
			return payments;
		},

		async update_invoice(doc, { fallbackOnNetworkError = true } = {}) {
			var vm = this;
			try {
				const r = await call("pospire.pospire.api.posapp.update_invoice", {
					data: doc,
				});
				if (r) {
					vm.invoice_doc = r;
				}
				return this.invoice_doc;
			} catch (err) {
				if (fallbackOnNetworkError && this.isLikelyNetworkError(err)) {
					// `update_invoice` is live-only in the registry, so when the
					// cashier is offline we fall back to the local cart snapshot
					// and continue into the payment step. Final submit goes through
					// `submit_invoice`, which is offline-capable and queueable.
					toast.info(
						__("Offline mode: preparing payment from local cart data."),
					);
					const localDoc = this.get_invoice_doc();
					// Keep the till number so the queued sale is named with it.
					if (doc.pospire_terminal_number) {
						localDoc.pospire_terminal_number = doc.pospire_terminal_number;
					}
					this.invoice_doc = localDoc;
					return localDoc;
				}
				throw err;
			}
		},

		async update_invoice_from_order(doc) {
			var vm = this;
			const r = await call("pospire.pospire.api.posapp.update_invoice_from_order", {
				data: doc,
			});
			if (r) {
				vm.invoice_doc = r;
			}
			return this.invoice_doc;
		},

		async process_invoice() {
			const doc = this.get_invoice_doc();
			if (!(await this.attachTerminalNumber(doc))) {
				return null;
			}
			return this.update_invoice(doc);
		},

		// Puts the till's current number on a new cart. Returns false when Pay must stop.
		async attachTerminalNumber(doc) {
			// A cart already saved on the server keeps its name; returns never get a number.
			if (!this.pos_profile?.pospire_invoice_prefix || doc.is_return || doc.name) {
				return true;
			}
			// A brand-new till gets its counter from the claim started at profile load.
			await this.terminalClaim;
			// Without backdating, a cart held from an earlier day is sold today.
			if (!this.pos_profile.posa_allow_change_posting_date) {
				doc.posting_date = this.posting_date = datetime.nowdate();
			}
			try {
				doc.pospire_terminal_number = await currentNumber(
					this.pos_profile.name,
					doc.posting_date,
				);
				return true;
			} catch (err) {
				if (!(err instanceof TerminalNotReadyError)) throw err;
				toast.error(
					err instanceof TerminalDateError
						? __(
								"This till cannot number a sale dated {0}. Choose a date in this or the last financial year.",
								[doc.posting_date],
							)
						: __(
								"Invoice numbers for this till are not ready. Connect to the internet and reopen POSpire.",
							),
				);
				return false;
			}
		},

		async refreshTerminalClaim() {
			const profile = this.pos_profile?.name;
			if (!profile || !this.pos_profile.pospire_invoice_prefix || !connectivity.isOnline()) {
				return;
			}
			// A second tab is blanked by Pos.vue; it must not create a device key or claim the till first.
			if (!(await acquireTillLock())) return;
			// The device secret must be stored before claiming: the server links the till to it.
			if (!ensureDeviceKey()) {
				toast.error(
					__(
						"This browser cannot store data for POSpire, so it cannot hand out this till's invoice numbers. Allow this site to store data, then reopen POSpire.",
					),
				);
				return;
			}
			try {
				const claim = await call("pospire.pospire.api.terminal_number.claim_terminal", {
					pos_profile: profile,
					device_id: readDeviceId(),
				});
				await applyClaim(profile, claim);
			} catch (err) {
				if (err?.exc_type === "TerminalDeviceMismatch") {
					await forgetTerminal(profile).catch(() => {});
					toast.error(err.messages?.[0] || err.message);
				} else {
					console.warn("[Invoice] terminal claim failed", err);
				}
				return;
			}
			if (persistChecked) return;
			persistChecked = true;
			let persisted;
			try {
				persisted = await navigator.storage?.persist?.();
			} catch {
				return;
			}
			if (persisted === false) {
				toast.warning(
					__("This browser may clear offline data. Install POSpire as an app on this till."),
				);
			}
		},

		isLikelyNetworkError(err) {
			if (!err) return false;
			if (typeof err === "object") {
				const maybe = err;
				if (
					typeof maybe.status === "number" ||
					typeof maybe.statusCode === "number" ||
					typeof maybe.httpStatus === "number"
				) {
					return false;
				}
			}
			const msg = String(err?.message || err).toLowerCase();
			return (
				msg.includes("failed to fetch") ||
				msg.includes("network") ||
				msg.includes("connection refused") ||
				msg.includes("offline")
			);
		},

		async process_invoice_from_order() {
			const doc = await this.get_invoice_from_order_doc();
			if (!doc) {
				return null;
			}
			var up_invoice;
			if (doc.name) {
				up_invoice = await this.update_invoice_from_order(doc);
				return up_invoice;
			} else {
				return this.update_invoice_from_order(doc);
			}
		},

		/**
		 * Pay. The in-progress flag is claimed synchronously here, before any
		 * await. run_show_payment() awaits (the shift-lock check, then the
		 * invoice preparation) and used to set the flag only after the first
		 * await, so two quick clicks could both pass the guard.
		 */
		async show_payment() {
			if (this.processingPayment) {
				return;
			}
			this.processingPayment = true;
			try {
				await this.run_show_payment();
			} finally {
				this.processingPayment = false;
			}
		},

		async run_show_payment() {
			// H4: shift is closing-pending — refuse Pay so a new invoice
			// can't slip in under a closed shift. The cashier should open a
			// new shift (or void the closing in reconciliation if they
			// changed their mind — reconcilePendingClosuresFromOutbox returns
			// a voided shift to `open` and keeps its snapshot, so that really
			// is a route back and not just a suggestion). Durable check, not
			// the in-session flag: after a reload no event has fired.
			if (await this.isShiftLocked()) {
				toast.error(
					__(
						"This shift is closing. Open a new shift before submitting another invoice.",
					),
				);
				return;
			}

			if (!this.customer) {
				toast.error(__("Select a customer"));
				return;
			}

			if (!this.items.length) {
				toast.error(__("Select items to sell"));
				return;
			}

			// Offline + exclusive tax we can't compute: block Pay to avoid
			// undercharging. Inclusive is safe (price already includes tax).
			if (!connectivity.isOnline() && !this.inclusive_tax) {
				this.compute_offline_taxes();
				if (!this.offline_tax_supported) {
					toast.error(
						__(
							"Tax can't be calculated offline for this tax setup. Reconnect to take this payment.",
						),
					);
					return;
				}
			}

			if (!this.validate()) {
				return;
			}
			try {
				let invoice_doc = null;

				if (this.invoice_doc.doctype == "Sales Order") {
					invoice_doc = await this.process_invoice_from_order();
				} else if (this.invoice_doc.doctype == "Sales Invoice") {
					const sales_invoice_item = this.invoice_doc.items?.[0];
					let sales_invoice_item_doc = {};
					// Only query the child table when the invoice has already been
					// saved server-side (has a real Frappe name) AND the first item
					// has a server-side row name. A client-side-constructed doc
					// (offline fallback, fresh offer cart) has name=undefined, which
					// JSON.stringify strips to {}, causing a server-side TypeError.
					if (this.invoice_doc.name && sales_invoice_item?.name) {
						const siChildResult = await call(
							"pospire.pospire.api.posapp.get_sales_invoice_child_table",
							{
								sales_invoice: this.invoice_doc.name,
								sales_invoice_item: sales_invoice_item.name,
							},
						);
						if (siChildResult) {
							sales_invoice_item_doc = siChildResult;
						}
					}
					if (sales_invoice_item_doc.sales_order) {
						invoice_doc = await this.process_invoice_from_order();
					} else {
						invoice_doc = await this.process_invoice();
					}
				} else {
					invoice_doc = await this.process_invoice();
				}

				if (!invoice_doc) {
					return;
				}

				// Attach collected approval request names for server-side validation.
				// Overwrite any draft-persisted posa_submit_data with the definitive list.
				if (this.approved_requests_context.length) {
					invoice_doc.posa_submit_data = JSON.stringify({
						approved_requests: this.approved_requests_context.map(
							(r) => r.request_name,
						),
						approved_requests_context: this.approved_requests_context,
					});
				}

				this.eventBus.emit("show_payment", "true");
				this.eventBus.emit("send_invoice_doc_payment", {
					invoice_doc,
					inclusive_tax: this.inclusive_tax,
					is_return: invoice_doc.is_return,
				});
			} catch (error) {
				const errorMessage = String(error?.message || "");
				if (error?.exc_type === "TerminalNumberConflict") {
					// The server knows a later number; refresh the till's counter.
					await this.refreshTerminalClaim();
					toast.error(__("That invoice number was already used. Press Pay again."));
				} else if (errorMessage.includes("TimestampMismatchError")) {
					toast.error(
						__(
							"Payment is already being prepared for this return. Please wait and try again.",
						),
					);
				} else {
					toast.error(__("Unable to prepare payment. Please try again."));
				}
			}
		},

		validate() {
			let value = true;
			var vm = this;
			this.items.forEach((item) => {
				if (this.pos_profile.posa_max_discount_allowed && !item.posa_offer_applied) {
					if (item.discount_amount && this.flt(item.discount_amount) > 0) {
						// calc discount percentage
						const discount_percentage =
							(this.flt(item.discount_amount) * 100) /
							this.flt(item.price_list_rate);
						if (discount_percentage > this.pos_profile.posa_max_discount_allowed) {
							toast.error(
								__(
									`Discount percentage for item '{0}' cannot be greater than {1}%`,
									[item.item_name, this.pos_profile.posa_max_discount_allowed],
								),
							);
							value = false;
						}
					}
				}
				if (
					this.stock_settings.allow_negative_stock != 1 &&
					!this.pos_profile.posa_auto_stock_reconcile
				) {
					if (
						this.invoiceType == "Invoice" &&
						((item.is_stock_item && item.stock_qty && !item.actual_qty) ||
							(item.is_stock_item && item.stock_qty > item.actual_qty))
					) {
						toast.error(
							__(`The existing quantity '{0}' for item '{1}' is not enough`, [
								item.actual_qty,
								item.item_name,
							]),
						);
						value = false;
					}
				}
				if (item.qty == 0 && !item.posa_deleted) {
					toast.error(
						__(`Quantity for item '{0}' cannot be Zero (0)`, [item.item_name]),
					);
					value = false;
				}
				if (item.max_discount > 0 && item.discount_percentage > item.max_discount) {
					toast.error(
						__(`Maximum discount for Item {0} is {1}%`, [
							item.item_name,
							item.max_discount,
						]),
					);
					value = false;
				}
				if (item.has_serial_no) {
					if (
						!this.invoice_doc.is_return &&
						(!item.serial_no_selected ||
							item.stock_qty != item.serial_no_selected.length)
					) {
						toast.error(
							__(`Selected serial numbers of item {0} is incorrect`, [
								item.item_name,
							]),
						);
						value = false;
					}
				}
				if (item.has_batch_no) {
					if (
						!this.pos_profile.posa_auto_stock_reconcile &&
						item.stock_qty > item.actual_batch_qty
					) {
						toast.error(
							__(`The existing batch quantity of item {0} is not enough`, [
								item.item_name,
							]),
						);
						value = false;
					}
				}
				// The cap limits what a cashier may give away, not what a return
				// reverses: a return's discount was already granted and approved on
				// the sale. On a return both figures are negative, so the ratio
				// below reads as the sale's own discount percentage and would block
				// PAY on any sale discounted above the cap.
				if (
					this.pos_profile.posa_allow_user_to_edit_additional_discount &&
					!this.invoice_doc.is_return
				) {
					const clac_percentage = (this.discount_amount / this.Total) * 100;
					if (clac_percentage > this.pos_profile.posa_max_discount_allowed) {
						toast.error(
							__(`The discount should not be higher than {0}%`, [
								this.pos_profile.posa_max_discount_allowed,
							]),
						);
						value = false;
					}
				}
				if (this.invoice_doc.is_return) {
					if (this.subtotal >= 0) {
						toast.error(__(`Return Invoice Total Not Correct`));
						value = false;
						return value;
					}

					// Validate each item exists in original invoice
					this.items.forEach((item) => {
						// Use String() to avoid type mismatch between string and int item_code
						const return_item = this.return_doc.items.find(
							(element) => String(element.item_code) === String(item.item_code),
						);

						if (!return_item) {
							toast.error(
								__(
									`The item {0} cannot be returned because it is not in the invoice {1}`,
									[item.item_name, this.return_doc.name],
								),
							);
							value = false;
							return value;
						}

						const return_qty = Math.abs(item.qty);

						if (return_qty === 0) {
							toast.error(
								__(`Return quantity for item {0} cannot be zero`, [
									item.item_name,
								]),
							);
							value = false;
							return value;
						}

						if (return_qty > Math.abs(return_item.qty)) {
							toast.error(
								__(`The QTY of item {0} cannot be greater than {1}`, [
									item.item_name,
									Math.abs(return_item.qty),
								]),
							);
							value = false;
							return value;
						}
					});
				}
			});
			return value;
		},

		// ---------------------------------------------------------------------------
		// Offline-draft localStorage helpers
		// ---------------------------------------------------------------------------

		_offlineDraftKey() {
			const shiftKey =
				this.pos_opening_shift?.pos_offline_id ||
				this.pos_opening_shift?.name ||
				"unknown";
			return `pospire.offline_drafts.${shiftKey}`;
		},

		getLocalOfflineDrafts() {
			try {
				const raw = localStorage.getItem(this._offlineDraftKey());
				const drafts = raw ? JSON.parse(raw) : [];
				return Array.isArray(drafts) ? drafts : [];
			} catch {
				return [];
			}
		},

		saveLocalOfflineDraft(doc) {
			try {
				const drafts = this.getLocalOfflineDrafts();
				drafts.push(doc);
				localStorage.setItem(this._offlineDraftKey(), JSON.stringify(drafts));
				return true;
			} catch {
				return false;
			}
		},

		removeLocalOfflineDraft(name) {
			try {
				const drafts = this.getLocalOfflineDrafts().filter((d) => d.name !== name);
				localStorage.setItem(this._offlineDraftKey(), JSON.stringify(drafts));
			} catch {
				/* non-fatal */
			}
		},

		saveOfflineDraftAndClear(
			doc,
			message = __("Draft saved offline. Load it from 'Load Draft Sale' while offline."),
		) {
			if (!doc.items?.length) {
				toast.error(__("Nothing to save"));
				return null;
			}
			const offlineId =
				typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
					? crypto.randomUUID()
					: this.makeid(20);
			const draft = {
				...doc,
				name: `OFFLINE-DRAFT-${offlineId}`,
				customer_name: this.invoice_doc?.customer_name || doc.customer || this.customer,
				posting_time: new Date().toTimeString().slice(0, 8),
			};
			if (!this.saveLocalOfflineDraft(draft)) {
				toast.error(
					__(
						"Could not save the offline draft on this device. The cart was not cleared.",
					),
				);
				return null;
			}
			this.clear_invoice();
			this.eventBus.emit("cart_emptied");
			toast.info(message, { autoClose: 4000 });
			return draft;
		},

		// ---------------------------------------------------------------------------

		async get_draft_invoices() {
			var vm = this;
			try {
				const r = await call("pospire.pospire.api.posapp.get_draft_invoices", {
					pos_opening_shift: this.pos_opening_shift.name,
				});
				if (r) {
					// Terminal-numbered tills hold carts locally even when online.
					vm.eventBus.emit(
						"open_drafts",
						vm.pos_profile?.pospire_invoice_prefix
							? [...r, ...vm.getLocalOfflineDrafts()]
							: r,
					);
				}
			} catch (err) {
				if (this.isLikelyNetworkError(err) || !connectivity.isOnline()) {
					// Offline or network error: fall back to locally saved drafts.
					const localDrafts = vm.getLocalOfflineDrafts();
					vm.eventBus.emit("open_drafts", localDrafts);
					if (!localDrafts.length) {
						toast.info(
							__(
								"You are offline. No drafts saved on this device for this shift.",
							),
							{ autoClose: 4000 },
						);
					}
					return;
				}
				toast.error(
					err && err.message ? err.message : __("Error loading draft invoices"),
				);
			}
		},

		async get_draft_orders() {
			var vm = this;
			const r = await call("pospire.pospire.api.posapp.search_orders", {
				company: this.pos_profile.company,
				currency: this.pos_profile.currency,
			});
			if (r) {
				vm.eventBus.emit("open_orders", r);
			}
		},

		open_returns() {
			this.eventBus.emit("open_returns", {
				company: this.pos_profile.company,
				customer: this.customer || "",
			});
		},

		get_current_invoice_name() {
			return this.invoice_doc?.name || "";
		},

		close_payments() {
			this.eventBus.emit("show_payment", "false");
		},

		async update_items_details(items) {
			if (!items.length > 0) {
				return;
			}
			var vm = this;
			if (!vm.pos_profile) return;
			let r = null;
			try {
				r = await call("pospire.pospire.api.posapp.get_items_details", {
					pos_profile: vm.pos_profile,
					items_data: items,
				});
			} catch {
				// Offline: keep the cart as-is. Stock/serial/batch enrichment
				// is deferred until reconnect — the cart still totals using
				// the cached item prices.
				return;
			}
			if (r) {
				items.forEach((item) => {
					const updated_item = r.find(
						(element) => element.posa_row_id == item.posa_row_id,
					);
					item.actual_qty = updated_item.actual_qty;
					item.serial_no_data = updated_item.serial_no_data;
					item.batch_no_data = updated_item.batch_no_data;
					item.item_uoms = updated_item.item_uoms;
					item.has_batch_no = updated_item.has_batch_no;
					item.has_serial_no = updated_item.has_serial_no;
				});
			}
		},

		update_item_detail(item) {
			// preserve total field value
			let existingItem = this.items.find((i) => i.posa_row_id === item.posa_row_id);
			if (existingItem) {
				// Preserve the modified values before updating
				item.rate = existingItem.rate;
				item.amount = existingItem.amount;
			}
			// Now update the item normally (make sure this doesn’t override rate/amount)
			//this.set(this.items, this.items.indexOf(existingItem), item);
			this.$forceUpdate();
			//
			if (!item.item_code || this.invoice_doc.is_return) {
				return;
			}
			var vm = this;
			call("pospire.pospire.api.posapp.get_item_detail", {
				warehouse: this.pos_profile.warehouse,
				doc: this.get_invoice_doc(),
				price_list: this.pos_profile.price_list,
				item: {
					item_code: item.item_code,
					customer: this.customer,
					doctype: "Sales Invoice",
					name: "New Sales Invoice 1",
					company: this.pos_profile.company,
					conversion_rate: 1,
					qty: item.qty,
					price_list_rate: item.price_list_rate,
					child_docname: "New Sales Invoice Item 1",
					cost_center: this.pos_profile.cost_center,
					currency: this.pos_profile.currency,
					// plc_conversion_rate: 1,
					pos_profile: this.pos_profile.name,
					uom: item.uom,
					tax_category: "",
					transaction_type: "selling",
					update_stock: this.pos_profile.update_stock,
					price_list: this.get_price_list(),
					has_batch_no: item.has_batch_no,
					has_serial_no: item.has_serial_no,
					serial_no: item.serial_no,
					batch_no: item.batch_no,
					is_stock_item: item.is_stock_item,
				},
			}).then((r) => {
				if (r) {
					const data = r;
					item.serial_no_data = data.serial_no_data || [];
					item.serial_no_selected = item.serial_no_selected || [];
					item.serial_no_selected_count = item.serial_no_selected.length;
					if (data.batch_no_data) {
						item.batch_no_data = data.batch_no_data;
					}
					if (
						item.has_batch_no &&
						vm.pos_profile.posa_auto_set_batch &&
						!item.batch_no &&
						data.batch_no_data
					) {
						item.batch_no_data = data.batch_no_data;
						vm.set_batch_qty(item, item.batch_no, false);
					}
					if (data.has_pricing_rule) {
					} else if (
						vm.pos_profile.posa_apply_customer_discount &&
						vm.customer_info.posa_discount > 0 &&
						vm.customer_info.posa_discount <= 100
					) {
						if (
							item.posa_is_offer == 0 &&
							!item.posa_is_replace &&
							item.posa_offer_applied == 0
						) {
							if (item.max_discount > 0) {
								item.discount_percentage =
									item.max_discount < vm.customer_info.posa_discount
										? item.max_discount
										: vm.customer_info.posa_discount;
							} else {
								item.discount_percentage = vm.customer_info.posa_discount;
							}
						}
					}
					if (!item.batch_price) {
						if (!item.is_free_item && !item.posa_is_offer && !item.posa_is_replace) {
							item.price_list_rate = data.price_list_rate;
						}
					}
					item.last_purchase_rate = data.last_purchase_rate;
					item.projected_qty = data.projected_qty;
					item.reserved_qty = data.reserved_qty;
					item.conversion_factor = data.conversion_factor;
					item.stock_qty = data.stock_qty;
					item.actual_qty = data.actual_qty;
					item.stock_uom = data.stock_uom;
					((item.has_serial_no = data.has_serial_no),
						(item.has_batch_no = data.has_batch_no),
						vm.calc_item_price(item));
				}
			}).catch(() => {
				// Offline: skip the per-item enrichment (price/stock/batch).
				// The cart row already has price_list_rate from the cached
				// items list; calc_item_price will use that.
				vm.calc_item_price(item);
			});
		},

		async fetch_customer_details() {
			var vm = this;
			if (this.customer) {
				let r = null;
				try {
					r = await call("pospire.pospire.api.posapp.get_customer_info", {
						customer: vm.customer,
					});
				} catch {
					// Offline: skip the customer-detail enrichment but still let
					// the price-list update fall through using whatever info we
					// already have.
				}
				if (r) {
					vm.customer_info = {
						...r,
					};
					if (vm.pos_profile.custom_allow_user_to_edit_item_total != 1) {
						vm.update_price_list(); // Run only if checkbox is NOT checked
					}
				}
				vm.update_price_list();
			}
		},

		get_price_list() {
			let price_list = this.pos_profile.selling_price_list;
			if (this.customer_info && this.pos_profile) {
				const { customer_price_list, customer_group_price_list } = this.customer_info;
				const pos_price_list = this.pos_profile.selling_price_list;
				if (customer_price_list && customer_price_list != pos_price_list) {
					price_list = customer_price_list;
				} else if (
					customer_group_price_list &&
					customer_group_price_list != pos_price_list
				) {
					price_list = customer_group_price_list;
				}
			}
			return price_list;
		},

		update_price_list() {
			let price_list = this.get_price_list();
			if (price_list == this.pos_profile.selling_price_list) {
				price_list = null;
			}
			this.eventBus.emit("update_customer_price_list", price_list);
		},
		// The original sale's Additional Discount as a percentage of the total it
		// was taken off. Mirrors get_return_discount_percentage() on the server,
		// and works unchanged on a return doc, whose figures are all negative.
		get_return_discount_percentage(sale) {
			const discount = flt(sale?.discount_amount);
			if (!discount) return 0;
			const charged = flt(
				sale.apply_discount_on === "Net Total" ? sale.net_total : sale.grand_total,
			);
			const base = charged + discount;
			return base ? (discount / base) * 100 : 0;
		},

		// A return reverses only the discount belonging to the goods coming back.
		// The customer never paid the discounted portion, so copying the whole
		// invoice discount onto a partial return overshoots the returned lines and
		// turns the credit note into a debit, which blocks PAY. Applying the
		// sale's percentage to the return's own total is what prorates it, and
		// keeps it exact when lines are taxed at different rates. Recomputed from
		// the lines rather than copied once, so qty edits and removals stay in step.
		//
		// This is the cashier's figure: `Total` is pre-tax, while the server reads
		// the same percentage against the return's pre-discount grand total. They
		// agree for tax-inclusive lines, and the server stays authoritative for
		// what is actually booked (see set_return_additional_discount).
		recompute_return_discount() {
			if (!this.invoice_doc?.is_return || this.return_discount_percentage === null) return;
			this.discount_amount = this.flt(
				(this.Total * this.return_discount_percentage) / 100,
				this.currency_precision,
			);
		},

		update_discount_umount() {
			let value = flt(this.additional_discount_percentage);
			value = parseFloat(value.toFixed(11));
			this.additional_discount_percentage = value;
			if (value >= -100 && value <= 100) {
				this.discount_amount = parseFloat(((this.Total * value) / 100).toFixed(12));
			} else {
				this.additional_discount_percentage = 0;
				this.discount_amount = 0;
			}
		},

		resetDiscountOnQtyChange(item) {
			item.discount_amount = 0.0; // Reset discount amount
			item.modified = true; // Mark as modified
			this.$forceUpdate();
			//this.set(this.items, this.items.indexOf(item), item);
		},

		applyCustomDiscount(item, value) {
			if (value < 0) {
				item.discount_amount = 0;
			} else {
				// Get item total from the field
				const itemTotal = this.parseFormattedCurrency(
					document.getElementById("total").value,
				);

				// Subtract discount amount from item total and update RATE
				item.rate = flt(item.rate) - flt(value);
				item.discount_amount = this.flt(value, this.currency_precision);
				// Cashier entered a discount larger than the item rate — floor
				// at 0 instead of letting ERPNext reject the whole submit.
				this.clamp_item_rate(item);

				// Mark the item as modified
				item.modified = true;
				this.$forceUpdate();
				//this.set(this.items, this.items.indexOf(item), item);
			}
		},

		calc_prices(item, value, $event) {
			let newValue = value?.srcElement?._value || 0;

			if (typeof newValue === "undefined" || newValue === null || newValue === "") {
				newValue = 0;
			}

			newValue = this.flt(this.parseFormattedCurrency(newValue), this.currency_precision);

			if ($event?.target?.id === "rate" || $event?.target?.id === "gridRate") {
				item.discount_percentage = 0;

				if (newValue < item.price_list_rate) {
					item.rate = newValue;
					item.discount_amount = this.flt(
						this.flt(item.price_list_rate) - this.flt(newValue),
						this.currency_precision,
					);
				} else if (newValue < 0) {
					item.rate = item.price_list_rate;
					item.discount_amount = 0;
				} else if (newValue > item.price_list_rate) {
					item.rate = newValue;
					item.discount_amount = 0;
				}
			} else if ($event?.target?.id === "discount_amount") {
				if (newValue < 0) {
					item.discount_amount = 0;
					item.discount_percentage = 0;
				} else {
					item.rate = this.flt(
						flt(item.price_list_rate) - flt(newValue),
						this.currency_precision,
					);
					item.discount_percentage = 0;
				}
			} else if ($event?.target?.id === "discount_percentage") {
				if (newValue < 0) {
					item.discount_amount = 0;
					item.discount_percentage = 0;
				} else {
					item.rate = this.flt(
						flt(item.price_list_rate) -
							(flt(item.price_list_rate) * flt(newValue)) / 100,
						this.currency_precision,
					);
					item.discount_amount = this.flt(
						flt(item.price_list_rate) - flt(item.rate),
						this.currency_precision,
					);
				}
			}

			// Floor at 0 in case a typed-in discount_amount > price_list_rate
			// or discount_percentage > 100 just got converted into a negative rate.
			this.clamp_item_rate(item);
			item.item_total = this.flt(flt(item.qty) * flt(item.rate), this.currency_precision);
		},

		/**
		 * Floor item rate at 0 (and cap the related discount fields so totals
		 * stay coherent) before ERPNext sees the row. Sales Invoice submit
		 * runs `validate_qty` which throws a ValidationError on `rate < 0`
		 * unless `Selling Settings.allow_negative_rates_for_items` is on.
		 * Pospire-style retail expectation: a stacked offer can take a line
		 * down to free, never below — so we clamp here rather than flip the
		 * global flag.
		 */
		clamp_item_rate(item) {
			if (flt(item.discount_percentage) > 100) {
				item.discount_percentage = 100;
			}
			const priceListRate = flt(item.price_list_rate);
			if (priceListRate > 0 && flt(item.discount_amount) > priceListRate) {
				item.discount_amount = this.flt(priceListRate, this.currency_precision);
			}
			if (flt(item.rate) < 0) {
				item.rate = 0;
			}
		},
		calc_item_price(item) {
			if (!item.posa_offer_applied) {
				if (item.price_list_rate) {
					item.rate = item.price_list_rate;
				}
			}
			if (item.discount_percentage) {
				item.rate =
					flt(item.price_list_rate) -
					(flt(item.price_list_rate) * flt(item.discount_percentage)) / 100;
				item.discount_amount = this.flt(
					flt(item.price_list_rate) - flt(item.rate),
					this.currency_precision,
				);
			} else if (item.discount_amount) {
				item.rate = this.flt(
					flt(item.price_list_rate) - flt(item.discount_amount),
					this.currency_precision,
				);
			}
			this.clamp_item_rate(item);
		},

		calc_uom(item, value) {
			const new_uom = item.item_uoms.find((element) => element.uom == value);
			item.conversion_factor = new_uom.conversion_factor;
			if (!item.posa_offer_applied) {
				item.discount_amount = 0;
				item.discount_percentage = 0;
			}
			if (item.batch_price) {
				item.price_list_rate = item.batch_price * new_uom.conversion_factor;
			}
			this.update_item_detail(item);
		},

		calc_stock_qty(item, value) {
			item.stock_qty = item.conversion_factor * value;
		},

		/**
		 * Handle qty changes for both regular and return invoices.
		 * For returns: user enters positive value, we store as negative.
		 * Display shows absolute value with "-" prefix for returns.
		 * For partial returns: enforces max_returnable_qty limit.
		 * Note: New items cannot be added in return mode (blocked in add_item).
		 */
		setReturnQty(item, inputValue) {
			// Parse the input value
			let newQty = parseFloat(inputValue) || 0;

			if (this.invoice_doc.is_return) {
				// For returns: user enters positive qty, we store as negative
				// Since we block adding new items in return mode, all items here are return items
				newQty = Math.abs(newQty);

				// Enforce max returnable quantity for partial returns
				if (item.max_returnable_qty && newQty > item.max_returnable_qty) {
					toast.warning(
						__("Cannot return more than {0} {1}. Already returned: {2}", [
							item.max_returnable_qty,
							item.uom || "",
							item.already_returned_qty || 0,
						]),
					);
					newQty = item.max_returnable_qty;
				}

				// Ensure at least 1 if qty was set
				if (newQty < 1 && inputValue) {
					newQty = 1;
				}

				item.qty = -newQty;
				item.stock_qty = item.conversion_factor * -newQty;
				item.amount = item.rate * -newQty;
			} else {
				// For regular invoices: use standard logic
				this.setFormatedFloat(item, "qty", null, false, inputValue);
				this.calc_stock_qty(item, parseFloat(inputValue) || 0);
			}
			this.$forceUpdate();
		},

		set_serial_no(item, value) {
			if (value !== undefined) {
				item.serial_no_selected = value || [];
			}
			if (!item.has_serial_no) return;
			item.serial_no = "";
			const selected_serials = item.serial_no_selected || [];
			selected_serials.forEach((element) => {
				const serial_no =
					element && typeof element === "object" ? element.serial_no : element;
				if (serial_no) {
					item.serial_no += serial_no + "\n";
				}
			});
			item.serial_no_selected_count = selected_serials.length;
			if (item.serial_no_selected_count != item.stock_qty) {
				const conversion_factor = flt(item.conversion_factor) || 1;
				item.qty = item.serial_no_selected_count / conversion_factor;
				this.calc_stock_qty(item, item.qty);
			}
			this.$forceUpdate();
		},

		set_batch_qty(item, value, update = true) {
			const autoStockReconcile = !!this.pos_profile.posa_auto_stock_reconcile;
			const selected_batch_no = value && typeof value === "object" ? value.batch_no : value;
			const existing_items = this.items.filter(
				(element) =>
					element.item_code == item.item_code && element.posa_row_id != item.posa_row_id,
			);
			const used_batches = {};
			item.batch_no_data.forEach((batch) => {
				used_batches[batch.batch_no] = {
					...batch,
					used_qty: 0,
					remaining_qty: batch.batch_qty,
				};
				existing_items.forEach((element) => {
					if (element.batch_no && element.batch_no == batch.batch_no) {
						used_batches[batch.batch_no].used_qty += element.qty;
						used_batches[batch.batch_no].remaining_qty -= element.qty;
						used_batches[batch.batch_no].batch_qty -= element.qty;
					}
				});
			});

			// set item batch_no based on:
			// 1. if batch has expiry_date we should use the batch with the nearest expiry_date
			// 2. if batch has no expiry_date we should use the batch with the earliest manufacturing_date
			// 3. we should not use batch with remaining_qty = 0
			// 4. we should the highest remaining_qty
			const batch_no_data = Object.values(used_batches)
				.filter((batch) => autoStockReconcile || batch.remaining_qty > 0)
				.sort((a, b) => {
					if (a.expiry_date && b.expiry_date) {
						return a.expiry_date - b.expiry_date;
					} else if (a.expiry_date) {
						return -1;
					} else if (b.expiry_date) {
						return 1;
					} else if (a.manufacturing_date && b.manufacturing_date) {
						return a.manufacturing_date - b.manufacturing_date;
					} else if (a.manufacturing_date) {
						return -1;
					} else if (b.manufacturing_date) {
						return 1;
					} else {
						return b.remaining_qty - a.remaining_qty;
					}
				});
			if (batch_no_data.length > 0) {
				let batch_to_use = null;
				if (selected_batch_no) {
					batch_to_use = batch_no_data.find(
						(batch) => batch.batch_no == selected_batch_no,
					);
				}
				if (!batch_to_use && autoStockReconcile && selected_batch_no) {
					batch_to_use = {
						batch_no: selected_batch_no,
						batch_qty: 0,
						expiry_date: null,
						batch_price: null,
					};
				}
				if (!batch_to_use && !autoStockReconcile) {
					batch_to_use = batch_no_data[0];
				}
				if (!batch_to_use) {
					item.batch_no = selected_batch_no || null;
					item.actual_batch_qty = null;
					item.batch_no_expiry_date = null;
					item.batch_price = null;
					item.batch_no_data = batch_no_data;
					return;
				}
				item.batch_no = batch_to_use.batch_no;
				item.actual_batch_qty = batch_to_use.batch_qty;
				item.batch_no_expiry_date = batch_to_use.expiry_date;
				if (batch_to_use.batch_price) {
					item.batch_price = batch_to_use.batch_price;
					item.price_list_rate = batch_to_use.batch_price;
					item.rate = batch_to_use.batch_price;
				} else if (update) {
					item.batch_price = null;
					this.update_item_detail(item);
				}
			} else if (autoStockReconcile && selected_batch_no) {
				item.batch_no = selected_batch_no;
				item.actual_batch_qty = 0;
				item.batch_no_expiry_date = null;
				item.batch_price = null;
			} else {
				item.batch_no = null;
				item.actual_batch_qty = null;
				item.batch_no_expiry_date = null;
				item.batch_price = null;
			}
			// update item batch_no_data from batch_no_data
			item.batch_no_data = batch_no_data;
		},

		shortOpenPayment(e) {
			if (e.key === "s" && (e.ctrlKey || e.metaKey)) {
				e.preventDefault();
				if (this.processingPayment) {
					return;
				}
				this.show_payment();
			}
		},

		async shortDeleteFirstItem(e) {
			if (e.key === "d" && (e.ctrlKey || e.metaKey)) {
				e.preventDefault();
				if (this.items[0]) await this.on_remove_item(this.items[0]);
			}
		},

		shortOpenFirstItem(e) {
			if (e.key === "a" && (e.ctrlKey || e.metaKey)) {
				e.preventDefault();
				this.expanded = [];
				if (this.items[0]) {
					this.expanded.push(this.items[0].posa_row_id);
				}
			}
		},

		shortSelectDiscount(e) {
			if (e.key === "z" && (e.ctrlKey || e.metaKey)) {
				e.preventDefault();
				this.$refs.discount.focus();
			}
		},

		makeid(length) {
			let result = "";
			const characters = "abcdefghijklmnopqrstuvwxyz0123456789";
			const charactersLength = characters.length;
			for (var i = 0; i < length; i++) {
				result += characters.charAt(Math.floor(Math.random() * charactersLength));
			}
			return result;
		},

		checkOfferIsAppley(item, offer) {
			let applied = false;
			const item_offers = JSON.parse(item.posa_offers);
			for (const row_id of item_offers) {
				const exist_offer = this.posa_offers.find((el) => row_id == el.row_id);
				if (exist_offer && exist_offer.offer_name == offer.name) {
					applied = true;
					break;
				}
			}
			return applied;
		},

		handelOffers() {
			const offers = [];
			this.posOffers.forEach((offer) => {
				if (offer.apply_on === "Item Code") {
					const itemOffer = this.getItemOffer(offer);
					if (itemOffer) {
						offers.push(itemOffer);
					}
				} else if (offer.apply_on === "Item Group") {
					const groupOffer = this.getGroupOffer(offer);
					if (groupOffer) {
						offers.push(groupOffer);
					}
				} else if (offer.apply_on === "Brand") {
					const brandOffer = this.getBrandOffer(offer);
					if (brandOffer) {
						offers.push(brandOffer);
					}
				} else if (offer.apply_on === "Transaction") {
					const transactionOffer = this.getTransactionOffer(offer);
					if (transactionOffer) {
						offers.push(transactionOffer);
					}
				}
			});

			this.setItemGiveOffer(offers);
			this.updatePosOffers(offers);
		},

		setItemGiveOffer(offers) {
			// Set item give offer for replace
			offers.forEach((offer) => {
				if (
					offer.apply_on == "Item Code" &&
					offer.apply_type == "Item Code" &&
					offer.replace_item
				) {
					offer.give_item = offer.item;
					offer.apply_item_code = offer.item;
				} else if (
					offer.apply_on == "Item Group" &&
					offer.apply_type == "Item Group" &&
					offer.replace_cheapest_item
				) {
					const offerItemCode = this.getCheapestItem(offer).item_code;
					offer.give_item = offerItemCode;
					offer.apply_item_code = offerItemCode;
				}
			});
		},

		getCheapestItem(offer) {
			let itemsRowID;
			if (typeof offer.items === "string") {
				itemsRowID = JSON.parse(offer.items);
			} else {
				itemsRowID = offer.items;
			}
			const itemsList = [];
			itemsRowID.forEach((row_id) => {
				itemsList.push(this.getItemFromRowID(row_id));
			});
			const result = itemsList.reduce(function (res, obj) {
				return !obj.posa_is_replace &&
					!obj.posa_is_offer &&
					obj.price_list_rate < res.price_list_rate
					? obj
					: res;
			});
			return result;
		},

		getItemFromRowID(row_id) {
			const item = this.items.find((el) => el.posa_row_id == row_id);
			return item;
		},

		checkQtyAnountOffer(offer, qty, amount) {
			let min_qty = false;
			let max_qty = false;
			let min_amt = false;
			let max_amt = false;
			const applys = [];

			if (offer.min_qty || offer.min_qty == 0) {
				if (qty >= offer.min_qty) {
					min_qty = true;
				}
				applys.push(min_qty);
			}

			if (offer.max_qty > 0) {
				if (qty <= offer.max_qty) {
					max_qty = true;
				}
				applys.push(max_qty);
			}

			if (offer.min_amt > 0) {
				if (amount >= offer.min_amt) {
					min_amt = true;
				}
				applys.push(min_amt);
			}

			if (offer.max_amt > 0) {
				if (amount <= offer.max_amt) {
					max_amt = true;
				}
				applys.push(max_amt);
			}
			let apply = false;
			if (!applys.includes(false)) {
				apply = true;
			}
			const res = {
				apply: apply,
				conditions: { min_qty, max_qty, min_amt, max_amt },
			};
			return res;
		},

		checkOfferCoupon(offer) {
			if (offer.coupon_based) {
				const coupon = this.posa_coupons.find((el) => offer.name == el.pos_offer);
				if (coupon) {
					offer.coupon = coupon.coupon;
					return true;
				} else {
					return false;
				}
			} else {
				offer.coupon = null;
				return true;
			}
		},

		getItemOffer(offer) {
			let apply_offer = null;
			if (offer.apply_on === "Item Code") {
				if (this.checkOfferCoupon(offer)) {
					this.items.forEach((item) => {
						if (!item.posa_is_offer && item.item_code === offer.item) {
							const items = [];
							if (
								offer.offer === "Item Price" &&
								item.posa_offer_applied &&
								!this.checkOfferIsAppley(item, offer)
							) {
							} else {
								const res = this.checkQtyAnountOffer(
									offer,
									item.stock_qty,
									item.stock_qty * item.price_list_rate,
								);
								if (res.apply) {
									items.push(item.posa_row_id);
									offer.items = items;
									apply_offer = offer;
								}
							}
						}
					});
				}
			}
			return apply_offer;
		},

		getGroupOffer(offer) {
			let apply_offer = null;
			if (offer.apply_on === "Item Group") {
				if (this.checkOfferCoupon(offer)) {
					const items = [];
					let total_count = 0;
					let total_amount = 0;
					this.items.forEach((item) => {
						if (!item.posa_is_offer && item.item_group === offer.item_group) {
							if (
								offer.offer === "Item Price" &&
								item.posa_offer_applied &&
								!this.checkOfferIsAppley(item, offer)
							) {
							} else {
								total_count += item.stock_qty;
								total_amount += item.stock_qty * item.price_list_rate;
								items.push(item.posa_row_id);
							}
						}
					});
					if (total_count || total_amount) {
						const res = this.checkQtyAnountOffer(offer, total_count, total_amount);
						if (res.apply) {
							offer.items = items;
							apply_offer = offer;
						}
					}
				}
			}
			return apply_offer;
		},

		getBrandOffer(offer) {
			let apply_offer = null;
			if (offer.apply_on === "Brand") {
				if (this.checkOfferCoupon(offer)) {
					const items = [];
					let total_count = 0;
					let total_amount = 0;
					this.items.forEach((item) => {
						if (!item.posa_is_offer && item.brand === offer.brand) {
							if (
								offer.offer === "Item Price" &&
								item.posa_offer_applied &&
								!this.checkOfferIsAppley(item, offer)
							) {
							} else {
								total_count += item.stock_qty;
								total_amount += item.stock_qty * item.price_list_rate;
								items.push(item.posa_row_id);
							}
						}
					});
					if (total_count || total_amount) {
						const res = this.checkQtyAnountOffer(offer, total_count, total_amount);
						if (res.apply) {
							offer.items = items;
							apply_offer = offer;
						}
					}
				}
			}
			return apply_offer;
		},
		getTransactionOffer(offer) {
			let apply_offer = null;
			if (offer.apply_on === "Transaction") {
				if (this.checkOfferCoupon(offer)) {
					let total_qty = 0;
					this.items.forEach((item) => {
						if (!item.posa_is_offer && !item.posa_is_replace) {
							total_qty += item.stock_qty;
						}
					});
					const items = [];
					const total_count = total_qty;
					const total_amount = this.Total;
					if (total_count || total_amount) {
						const res = this.checkQtyAnountOffer(offer, total_count, total_amount);
						if (res.apply) {
							this.items.forEach((item) => {
								items.push(item.posa_row_id);
							});
							offer.items = items;
							apply_offer = offer;
						}
					}
				}
			}
			return apply_offer;
		},

		updatePosOffers(offers) {
			this.eventBus.emit("update_pos_offers", offers);
		},

		updateInvoiceOffers(offers) {
			this.posa_offers.forEach((invoiceOffer) => {
				const existOffer = offers.find((offer) => invoiceOffer.row_id == offer.row_id);
				if (!existOffer) {
					this.removeApplyOffer(invoiceOffer);
				}
			});
			offers.forEach((offer) => {
				const existOffer = this.posa_offers.find(
					(invoiceOffer) => invoiceOffer.row_id == offer.row_id,
				);
				if (existOffer) {
					existOffer.items = JSON.stringify(offer.items);
					if (
						existOffer.offer === "Give Product" &&
						existOffer.give_item &&
						existOffer.give_item != offer.give_item
					) {
						const item_to_remove = this.items.find(
							(item) => item.posa_row_id == existOffer.give_item_row_id,
						);
						if (item_to_remove) {
							const updated_item_offers = offer.items.filter(
								(row_id) => row_id != item_to_remove.posa_row_id,
							);
							offer.items = updated_item_offers;
							this.remove_item(item_to_remove);
							existOffer.give_item_row_id = null;
							existOffer.give_item = null;
						}
						const newItemOffer = this.ApplyOnGiveProduct(offer);
						if (offer.replace_cheapest_item) {
							const cheapestItem = this.getCheapestItem(offer);
							const oldBaseItem = this.items.find(
								(el) => el.posa_row_id == item_to_remove.posa_is_replace,
							);
							newItemOffer.qty = item_to_remove.qty;
							if (oldBaseItem && !oldBaseItem.posa_is_replace) {
								oldBaseItem.qty += item_to_remove.qty;
							} else {
								const restoredItem = this.ApplyOnGiveProduct(
									{
										given_qty: item_to_remove.qty,
									},
									item_to_remove.item_code,
								);
								restoredItem.posa_is_offer = 0;
								this.items.unshift(restoredItem);
							}
							newItemOffer.posa_is_offer = 0;
							newItemOffer.posa_is_replace = cheapestItem.posa_row_id;
							const diffQty = cheapestItem.qty - newItemOffer.qty;
							if (diffQty <= 0) {
								newItemOffer.qty += diffQty;
								this.remove_item(cheapestItem);
								newItemOffer.posa_row_id = cheapestItem.posa_row_id;
								newItemOffer.posa_is_replace = newItemOffer.posa_row_id;
							} else {
								cheapestItem.qty = diffQty;
							}
						}
						this.items.unshift(newItemOffer);
						existOffer.give_item_row_id = newItemOffer.posa_row_id;
						existOffer.give_item = newItemOffer.item_code;
					} else if (
						existOffer.offer === "Give Product" &&
						existOffer.give_item &&
						existOffer.give_item == offer.give_item &&
						(offer.replace_item || offer.replace_cheapest_item)
					) {
						this.$nextTick(function () {
							const offerItem = this.getItemFromRowID(existOffer.give_item_row_id);
							const diff = offer.given_qty - offerItem.qty;
							if (diff > 0) {
								const itemsRowID = JSON.parse(existOffer.items);
								const itemsList = [];
								itemsRowID.forEach((row_id) => {
									itemsList.push(this.getItemFromRowID(row_id));
								});
								const existItem = itemsList.find(
									(el) =>
										el.item_code == offerItem.item_code &&
										el.posa_is_replace != offerItem.posa_row_id,
								);
								if (existItem) {
									const diffExistQty = existItem.qty - diff;
									if (diffExistQty > 0) {
										offerItem.qty += diff;
										existItem.qty -= diff;
									} else {
										offerItem.qty += existItem.qty;
										this.remove_item(existItem);
									}
								}
							}
						});
					} else if (existOffer.offer === "Item Price") {
						this.ApplyOnPrice(offer);
					} else if (existOffer.offer === "Grand Total") {
						this.ApplyOnTotal(offer);
					}
					this.addOfferToItems(existOffer);
				} else {
					this.applyNewOffer(offer);
				}
			});
		},

		removeApplyOffer(invoiceOffer) {
			if (invoiceOffer.offer === "Item Price") {
				this.RemoveOnPrice(invoiceOffer);
				const index = this.posa_offers.findIndex(
					(el) => el.row_id === invoiceOffer.row_id,
				);
				this.posa_offers.splice(index, 1);
			}
			if (invoiceOffer.offer === "Give Product") {
				const item_to_remove = this.items.find(
					(item) => item.posa_row_id == invoiceOffer.give_item_row_id,
				);
				const index = this.posa_offers.findIndex(
					(el) => el.row_id === invoiceOffer.row_id,
				);
				this.posa_offers.splice(index, 1);
				this.remove_item(item_to_remove);
			}
			if (invoiceOffer.offer === "Grand Total") {
				this.RemoveOnTotal(invoiceOffer);
				const index = this.posa_offers.findIndex(
					(el) => el.row_id === invoiceOffer.row_id,
				);
				this.posa_offers.splice(index, 1);
			}
			if (invoiceOffer.offer === "Loyalty Point") {
				const index = this.posa_offers.findIndex(
					(el) => el.row_id === invoiceOffer.row_id,
				);
				this.posa_offers.splice(index, 1);
			}
			this.deleteOfferFromItems(invoiceOffer);
		},

		applyNewOffer(offer) {
			if (offer.offer === "Item Price") {
				this.ApplyOnPrice(offer);
			}
			if (offer.offer === "Give Product") {
				let itemsRowID;
				if (typeof offer.items === "string") {
					itemsRowID = JSON.parse(offer.items);
				} else {
					itemsRowID = offer.items;
				}
				if (
					offer.apply_on == "Item Code" &&
					offer.apply_type == "Item Code" &&
					offer.replace_item
				) {
					const item = this.ApplyOnGiveProduct(offer, offer.item);
					item.posa_is_replace = itemsRowID[0];
					const baseItem = this.items.find(
						(el) => el.posa_row_id == item.posa_is_replace,
					);
					const diffQty = baseItem.qty - offer.given_qty;
					item.posa_is_offer = 0;
					if (diffQty <= 0) {
						item.qty = baseItem.qty;
						this.remove_item(baseItem);
						item.posa_row_id = item.posa_is_replace;
					} else {
						baseItem.qty = diffQty;
					}
					this.items.unshift(item);
					offer.give_item_row_id = item.posa_row_id;
				} else if (
					offer.apply_on == "Item Group" &&
					offer.apply_type == "Item Group" &&
					offer.replace_cheapest_item
				) {
					const itemsList = [];
					itemsRowID.forEach((row_id) => {
						itemsList.push(this.getItemFromRowID(row_id));
					});
					const baseItem = itemsList.find((el) => el.item_code == offer.give_item);
					const item = this.ApplyOnGiveProduct(offer, offer.give_item);
					item.posa_is_offer = 0;
					item.posa_is_replace = baseItem.posa_row_id;
					const diffQty = baseItem.qty - offer.given_qty;
					if (diffQty <= 0) {
						item.qty = baseItem.qty;
						this.remove_item(baseItem);
						item.posa_row_id = item.posa_is_replace;
					} else {
						baseItem.qty = diffQty;
					}
					this.items.unshift(item);
					offer.give_item_row_id = item.posa_row_id;
				} else {
					const item = this.ApplyOnGiveProduct(offer);
					this.items.unshift(item);
					if (item) {
						offer.give_item_row_id = item.posa_row_id;
					}
				}
			}
			if (offer.offer === "Grand Total") {
				this.ApplyOnTotal(offer);
			}
			if (offer.offer === "Loyalty Point") {
				toast.success(__("Loyalty Point Offer Applied"));
			}

			const newOffer = {
				offer_name: offer.name,
				row_id: offer.row_id,
				apply_on: offer.apply_on,
				offer: offer.offer,
				items: JSON.stringify(offer.items),
				give_item: offer.give_item,
				give_item_row_id: offer.give_item_row_id,
				offer_applied: offer.offer_applied,
				coupon_based: offer.coupon_based,
				coupon: offer.coupon,
			};
			this.posa_offers.push(newOffer);
			this.addOfferToItems(newOffer);
		},

		ApplyOnGiveProduct(offer, item_code) {
			if (!item_code) {
				item_code = offer.give_item;
			}
			const items = this.allItems;
			const item = items.find((item) => item.item_code == item_code);
			if (!item) {
				return;
			}
			const new_item = { ...item };
			new_item.qty = offer.given_qty;
			new_item.stock_qty = offer.given_qty;
			new_item.rate = offer.discount_type === "Rate" ? offer.rate : item.rate;
			new_item.discount_amount =
				offer.discount_type === "Discount Amount" ? offer.discount_amount : 0;
			new_item.discount_percentage =
				offer.discount_type === "Discount Percentage" ? offer.discount_percentage : 0;
			new_item.discount_amount_per_item = 0;
			new_item.uom = item.uom ? item.uom : item.stock_uom;
			new_item.actual_batch_qty = "";
			new_item.conversion_factor = 1;
			new_item.posa_offers = JSON.stringify([]);
			new_item.posa_offer_applied = 0;
			new_item.posa_is_offer = 1;
			new_item.posa_is_replace = null;
			new_item.posa_notes = "";
			new_item.posa_delivery_date = "";
			new_item.is_free_item =
				(offer.discount_type === "Rate" && !offer.rate) ||
				(offer.discount_type === "Discount Percentage" && offer.discount_percentage == 0)
					? 1
					: 0;
			new_item.posa_row_id = this.makeid(20);
			new_item.price_list_rate =
				(offer.discount_type === "Rate" && !offer.rate) ||
				(offer.discount_type === "Discount Percentage" && offer.discount_percentage == 0)
					? 0
					: item.rate;
			if (
				(!this.pos_profile.posa_auto_set_batch && new_item.has_batch_no) ||
				new_item.has_serial_no
			) {
				this.expanded.push(new_item.posa_row_id);
			}
			this.update_item_detail(new_item);
			return new_item;
		},

		ApplyOnPrice(offer) {
			this.items.forEach((item) => {
				if (offer.items.includes(item.posa_row_id)) {
					const item_offers = JSON.parse(item.posa_offers);
					if (!item_offers.includes(offer.row_id)) {
						if (offer.discount_type === "Rate") {
							item.rate = offer.rate;
						} else if (offer.discount_type === "Discount Percentage") {
							item.discount_percentage += offer.discount_percentage;
						} else if (offer.discount_type === "Discount Amount") {
							item.discount_amount += offer.discount_amount;
						}
						item.posa_offer_applied = 1;
						// `calc_item_price` recomputes rate from discount and clamps
						// it at 0 (see clamp_item_rate). For "Rate" offers it also
						// catches the rare case where offer.rate was misconfigured
						// to a negative value.
						this.calc_item_price(item);
					}
				}
			});
		},

		RemoveOnPrice(offer) {
			this.items.forEach((item) => {
				const item_offers = JSON.parse(item.posa_offers);
				if (item_offers.includes(offer.row_id)) {
					const originalOffer = this.posOffers.find((el) => el.name == offer.offer_name);
					if (originalOffer) {
						if (originalOffer.discount_type === "Rate") {
							item.rate = item.price_list_rate;
						} else if (originalOffer.discount_type === "Discount Percentage") {
							item.discount_percentage -= offer.discount_percentage;
							if (!item.discount_percentage) {
								item.discount_percentage = 0;
								item.discount_amount = 0;
								item.rate = item.price_list_rate;
							}
						} else if (originalOffer.discount_type === "Discount Amount") {
							item.discount_amount -= offer.discount_amount;
						}
						this.calc_item_price(item);
					}
				}
			});
		},

		ApplyOnTotal(offer) {
			if (!offer.name) {
				offer = this.posOffers.find((el) => el.name == offer.offer_name);
			}
			if (
				(!this.discount_percentage_offer_name ||
					this.discount_percentage_offer_name == offer.name) &&
				offer.discount_percentage > 0 &&
				offer.discount_percentage <= 100
			) {
				this.discount_amount = this.flt(
					(flt(this.Total) * flt(offer.discount_percentage)) / 100,
					this.currency_precision,
				);
				this.discount_percentage_offer_name = offer.name;
			}
		},

		RemoveOnTotal(offer) {
			if (
				this.discount_percentage_offer_name &&
				this.discount_percentage_offer_name == offer.offer_name
			) {
				this.discount_amount = 0;
				this.discount_percentage_offer_name = null;
			}
		},

		addOfferToItems(offer) {
			const offer_items = JSON.parse(offer.items);
			offer_items.forEach((el) => {
				this.items.forEach((exist_item) => {
					if (exist_item.posa_row_id == el) {
						const item_offers = JSON.parse(exist_item.posa_offers);
						if (!item_offers.includes(offer.row_id)) {
							item_offers.push(offer.row_id);
							if (offer.offer === "Item Price") {
								exist_item.posa_offer_applied = 1;
							}
						}
						exist_item.posa_offers = JSON.stringify(item_offers);
					}
				});
			});
		},

		deleteOfferFromItems(offer) {
			const offer_items = JSON.parse(offer.items);
			offer_items.forEach((el) => {
				this.items.forEach((exist_item) => {
					if (exist_item.posa_row_id == el) {
						const item_offers = JSON.parse(exist_item.posa_offers);
						const updated_item_offers = item_offers.filter(
							(row_id) => row_id != offer.row_id,
						);
						if (offer.offer === "Item Price") {
							exist_item.posa_offer_applied = 0;
						}
						exist_item.posa_offers = JSON.stringify(updated_item_offers);
					}
				});
			});
		},

		validate_due_date(item) {
			const today = datetime.now_date();
			const parse_today = Date.parse(today);
			const new_date = Date.parse(item.posa_delivery_date);
			if (new_date < parse_today) {
				setTimeout(() => {
					item.posa_delivery_date = today;
				}, 0);
			}
		},
		// load_print_page() moved to hardwareUtils.js (shared with Payments.vue
		// and printReceipt()) — this mixin already provides it.

		async print_draft_invoice() {
			if (this.printingDraft) return;
			if (!this.pos_profile.posa_allow_print_draft_invoices) {
				toast.error(__(`You are not allowed to print draft invoices`));
				return;
			}
			// Held carts on a terminal-numbered till stay on the till, so there is
			// no server draft to print.
			if (this.pos_profile.pospire_invoice_prefix) {
				toast.error(__("Draft invoices cannot be printed on a till with invoice numbers."));
				return;
			}
			this.printingDraft = true;
			try {
				let invoice_name = this.get_current_invoice_name();
				const invoice_doc = await this.save_and_clear_invoice();
				if (!invoice_doc) {
					return;
				}
				invoice_name = invoice_doc.name ? invoice_doc.name : invoice_name;
				// Routed through the shared printReceipt() entry point (same as
				// every other print path) instead of this component's own
				// hardwareConfiguration + /printview fallback — that duplicate
				// path had no offline handling: it would open a broken /printview
				// window instead of the "needs a connection" message everywhere
				// else shows. A draft invoice is always a real, saved server
				// document (save_and_clear_invoice already ran), never an
				// offline/outbox one, so the plain `{ name }` shape is correct.
				await this.printReceipt({ name: invoice_name });
			} finally {
				this.printingDraft = false;
			}
		},
		async set_delivery_charges() {
			var vm = this;
			if (
				!this.pos_profile ||
				!this.customer ||
				!this.pos_profile.posa_use_delivery_charges
			) {
				this.delivery_charges = [];
				this.delivery_charges_rate = 0;
				this.selected_delivery_charge = "";
				return;
			}
			this.delivery_charges_rate = 0;
			this.selected_delivery_charge = "";
			const r = await call("pospire.pospire.api.posapp.get_applicable_delivery_charges", {
				company: this.pos_profile.company,
				pos_profile: this.pos_profile.name,
				customer: this.customer,
			});
			if (r) {
				if (r?.length) {
					vm.delivery_charges = r;
				}
			}
		},
		deliveryChargesFilter(itemText, queryText, itemRow) {
			const item = itemRow.raw;
			const textOne = item.name.toLowerCase();
			const searchText = queryText.toLowerCase();
			return textOne.indexOf(searchText) > -1;
		},
		update_delivery_charges() {
			if (this.selected_delivery_charge) {
				this.delivery_charges_rate = this.selected_delivery_charge.rate;
			} else {
				this.delivery_charges_rate = 0;
			}
		},
		/**
		 * Durable lock check.
		 *
		 * `shiftClosingPending` is only the in-session signal: after a reload
		 * no `shift_closing_pending` event has fired in this session, and the
		 * cart must not accept items on a shift whose close is already queued.
		 * So fall through to the shift row, keyed on the ACTIVE shift's
		 * lifecycle UUID — isSellingBlocked() returns true only when that shift
		 * is itself closing, never because some other shift is.
		 *
		 * The fast path must honour `closingPendingShiftId` for the same
		 * reason. Relying on `register_pos_data` to clear the flag is not
		 * enough: a shift change can arrive via `register_pos_profile` alone
		 * (applyOpeningSnapshot(r) when the live response differs from the
		 * cached snapshot), which would otherwise strand shift A's lock on
		 * shift B. An unattributed lock (no id in the payload) still blocks —
		 * we can't prove it belongs to another shift.
		 */
		async isShiftLocked() {
			const activeId = this.pos_opening_shift?.pospire_lifecycle_id;
			if (
				this.shiftClosingPending &&
				(!this.closingPendingShiftId || this.closingPendingShiftId === activeId)
			) {
				return true;
			}
			if (!activeId) return false;
			try {
				const { isSellingBlocked } = await import("@/offline/shift-lifecycle");
				return await isSellingBlocked(activeId);
			} catch {
				// Fail open — never block a cashier from selling because of a
				// storage error.
				return false;
			}
		},
	},

	mounted() {
		this.observeCartWidth();
		//
		this.get_sales_person_names();
		if (this.invoice_doc && this.invoice_doc.inclusive_tax === undefined) {
			this.invoice_doc.inclusive_tax = this.inclusive_tax;
			}
			//
			this.onBus("register_pos_profile", (data) => {
				this.pos_profile = data.pos_profile;
				this.customer = data.pos_profile.customer;
				this.pos_opening_shift = data.pos_opening_shift;
				// Closing-pending is NOT read off the snapshot any more — it
				// lives on the durable shift row and is resolved lazily by
				// isShiftLocked(), via this shift's `pospire_lifecycle_id`.
				this.stock_settings = data.stock_settings;
				this.float_precision = window.sys_defaults?.float_precision || 2;
				this.currency_precision = window.sys_defaults?.currency_precision || 2;
				this.invoiceType = this.pos_profile.posa_default_sales_order ? "Order" : "Invoice";
				this.inclusive_tax = Boolean(this.pos_profile.posa_tax_inclusive);
				this.load_approval_config();
				// Prime the tax config while online so it's cached for offline use.
				this.load_offline_tax_config();
				// Same for the printer/template/formatting config — required
				// for offline receipts to print at all.
				this.load_print_config();
				this.terminalClaim = this.refreshTerminalClaim();
		});
		this.onBus("auto_set_delivery_charge", () => {
			if (this.delivery_charges.length > 0 && !this.selected_delivery_charge) {
				// optionally pick based on is_default
				const default_charge = this.delivery_charges.find((dc) => dc.is_default);
				this.selected_delivery_charge = default_charge || this.delivery_charges[0];
				this.update_delivery_charges();
			}
		});
		this.onBus("add_item", async (item) => {
			if (await this.isShiftLocked()) {
				toast.warning(
					__(
						"This shift is closing. Its closing entry is queued. Open a new shift before ringing up another sale.",
					),
					{ autoClose: 5000 },
				);
				return;
			}
			this.add_item(item);
		});

		// H4: Pos.vue emits this when the offline closing is queued (and
		// again on reload, from the durable shift row). The lock applies only
		// while the shift the cashier is actively on is itself closing — a
		// closing-pending shift A must not lock selling on a freshly opened
		// shift B, because chained offline shifts are supported and blocking
		// them would halt sales during exactly the outage offline mode exists
		// for. These three listeners are the fast in-session signal only;
		// isShiftLocked() below is the durable answer.
		this.onBus("shift_closing_pending", (payload) => {
			this.closingPendingShiftId = payload?.shift_lifecycle_id ?? null;
			this.shiftClosingPending = true;
		});
		this.onBus("shift_closing_complete", (payload) => {
			if (
				payload?.shift_lifecycle_id &&
				this.closingPendingShiftId &&
				payload.shift_lifecycle_id !== this.closingPendingShiftId
			) {
				return; // a different shift's closing resolved — stay locked
			}
			this.closingPendingShiftId = null;
			this.shiftClosingPending = false;
		});
		this.onBus("register_pos_data", () => {
			// A new shift was just opened, so whatever was closing is no longer
			// the shift the cashier is on. Clearing the in-session flag hands
			// the decision back to isShiftLocked(), which reads the NEW shift's
			// row and correctly allows selling on it.
			this.closingPendingShiftId = null;
			this.shiftClosingPending = false;
		});
		this.onBus("update_customer", (customer) => {
			// Customer.vue's watcher pairs `update_customer` with
			// `update_customer_offline_id` in the same tick (it derives the
			// offline_id from the customers list). So we MUST NOT reset
			// offline_id here — doing so would erase the value the paired
			// listener just set.
			this.customer = customer;
		});
		this.onBus("update_customer_offline_id", (offlineId) => {
			this.customer_offline_id = offlineId;
		});

		// When an offline-created customer finally syncs, Customer.vue's
		// onSynced listener emits `customer_renamed` with the old provisional
		// name and the new server doc name. Swap any in-memory references so
		// the cart shows the real name and the customer_offline_id is no
		// longer needed (the link is now stable). Future invoices reference
		// the real name natively; the server-side `_resolve_customer_by_offline_id`
		// path stays correct for any invoice already queued under the old id.
		this.onBus("customer_renamed", ({ old_name, new_name } = {}) => {
			if (!old_name || !new_name || old_name === new_name) return;
			if (this.customer === old_name) {
				this.customer = new_name;
				// The offline_id link is no longer needed at the cart level —
				// the customer is now a real server doc. Server-side resolution
				// for already-queued invoices that captured the old offline_id
				// continues to work unchanged.
				this.customer_offline_id = null;
			}
			if (this.invoice_doc && this.invoice_doc.customer === old_name) {
				this.invoice_doc.customer = new_name;
				if (this.invoice_doc.customer_offline_id) {
					this.invoice_doc.customer_offline_id = null;
				}
			}
		});
		this.onBus("fetch_customer_details", () => {
			this.fetch_customer_details();
		});
		this.onBus("clear_invoice", ({ submitted = false } = {}) => {
			this.clear_invoice({ submitted });
		});
		this.onBus("load_invoice", (data) => {
			this.load_invoice(data);
			// Sales Person
			this.items = data.items.map((item) => ({
				...item,
				sales_person: item.custom_sales_person || "", // Map backend field to frontend
			}));
			//
		});
		this.onBus("load_order", (data) => {
			this.new_order(data);
			// this.eventBus.emit("set_pos_coupons", data.posa_coupons);
		});
		this.onBus("set_offers", (data) => {
			this.posOffers = data;
		});
		this.onBus("update_invoice_offers", (data) => {
			this.updateInvoiceOffers(data);
		});
		this.onBus("update_invoice_coupons", (data) => {
			this.posa_coupons = data;
			this.handelOffers();
		});
		this.onBus("set_all_items", (data) => {
			this.allItems = data;
			this.items.forEach((item) => {
				this.update_item_detail(item);
			});
		});
		this.onBus("load_return_invoice", (data) => {
			this.load_invoice(data.invoice_doc);
			this.return_doc = data.return_doc;
			this.return_discount_percentage = this.get_return_discount_percentage(data.return_doc);
			this.recompute_return_discount();
		});
		this.onBus("set_new_line", (data) => {
			this.new_line = data;
		});
	},
	created() {
		document.addEventListener("keydown", this.shortOpenPayment.bind(this));
		document.addEventListener("keydown", this.shortDeleteFirstItem.bind(this));
		document.addEventListener("keydown", this.shortOpenFirstItem.bind(this));
		document.addEventListener("keydown", this.shortSelectDiscount.bind(this));
	},
	unmounted() {
		if (this.cartResizeObserver) this.cartResizeObserver.disconnect();
		document.removeEventListener("keydown", this.shortOpenPayment);
		document.removeEventListener("keydown", this.shortDeleteFirstItem);
		document.removeEventListener("keydown", this.shortOpenFirstItem);
		document.removeEventListener("keydown", this.shortSelectDiscount);
	},
	watch: {
		cartQtyByCode(byCode) {
			this.eventBus.emit("cart_qty_changed", byCode);
		},
		inclusive_tax(newVal) {
			if (this.invoice_doc) {
				this.invoice_doc.inclusive_tax = newVal;
			}
		},
		customer() {
			this.close_payments();
			this.eventBus.emit("set_customer", this.customer);
			this.fetch_customer_details();
			this.set_delivery_charges();
		},
		customer_info() {
			this.eventBus.emit("set_customer_info_to_edit", this.customer_info);
		},
		expanded(data_value) {
			// this.update_items_details(data_value);
			if (data_value.length > 0) {
				// Only update if item does not already have modified values
				let expandedItem = this.items.find(
					(i) => i.posa_row_id === data_value[0],
				);

				if (expandedItem && !expandedItem.modified) {
					this.update_item_detail(expandedItem);
				}
			}
		},
		discount_percentage_offer_name() {
			this.eventBus.emit("update_discount_percentage_offer_name", {
				value: this.discount_percentage_offer_name,
			});
		},
		items: {
			deep: true,
			handler(items) {
				// Sales Person
				this.updateSalesTeam();
				//
				this.recompute_return_discount();
				this.handelOffers();
				this.$forceUpdate();
			},
		},
		invoiceType() {
			this.eventBus.emit("update_invoice_type", this.invoiceType);
		},
		discount_amount() {
			if (!this.discount_amount || this.discount_amount == 0) {
				this.additional_discount_percentage = 0;
			} else if (this.pos_profile.posa_use_percentage_discount) {
				this.additional_discount_percentage = (this.discount_amount / this.Total) * 100;
			} else {
				this.additional_discount_percentage = 0;
			}
		},
	},
};
</script>

<style scoped>
.border_line_bottom {
	border-bottom: 1px solid var(--pospire-border);
}

.disable-events {
	pointer-events: none;
}

/* .pay-button {
  background: linear-gradient(45deg, #4caf50 0%, #66bb6a 100%) !important;
  box-shadow: 0 8px 16px rgba(76, 175, 80, 0.3) !important;
  transition: all 0.3s ease !important;
  border-radius: 16px !important;
}

.pay-button:hover {
  transform: translateY(-2px) !important;
  box-shadow: 0 12px 20px rgba(76, 175, 80, 0.4) !important;
} */

/* .pay-text {
  font-size: 1.1rem;
  font-weight: 700;
  letter-spacing: 0.5px;
  text-transform: uppercase;
} */

/* ==========================================================================
   Redesigned cart and checkout (spec sections 3.3, 3.4 and 5). New class names
   are used on purpose: .btn-primary-action, .pospire-invoice-footer and
   .pos-footer-section carry !important rules in the shared global stylesheet.
   ========================================================================== */

/* Cart table */
:deep(.v-data-table thead th) {
	background: color-mix(in srgb, var(--pos-primary) 12%, var(--pos-surface)) !important;
	color: var(--pos-text) !important;
	font-size: var(--pos-font-meta) !important;
	font-weight: 600 !important;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	height: 40px !important;
	border-bottom: 1px solid var(--pos-divider) !important;
}

:deep(.v-data-table tbody tr) {
	height: var(--pos-cart-row-height) !important;
}

:deep(.v-data-table tbody td) {
	border-bottom: 1px solid var(--pos-divider) !important;
}

@media (hover: hover) and (pointer: fine) {
	:deep(.v-data-table tbody tr:hover) {
		background: var(--pos-primary-tint) !important;
	}
}

.pos-cart-item {
	display: flex;
	align-items: center;
	gap: var(--pos-space-3);
	min-width: 0;
}

.pos-cart-thumb {
	flex: 0 0 40px;
	width: 40px;
	height: 40px;
	border-radius: var(--pos-radius-sm);
	overflow: hidden;
	border: 1px solid var(--pos-divider);
	background: var(--pos-bg);
}

.pos-qty-stepper {
	display: flex;
	align-items: center;
	justify-content: center;
	flex-wrap: wrap;
	gap: 4px;
	min-width: 132px;
}

.pos-offer-tag {
	display: inline-block;
	margin-left: 6px;
	padding: 1px 8px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
	line-height: 1.5;
	color: var(--pos-primary-text);
	background: var(--pos-primary-tint);
	vertical-align: middle;
}

.pos-qty-stepper .pos-qty-field {
	flex: 0 0 64px;
	max-width: 64px;
}

.pos-qty-stepper .pos-qty-field :deep(.v-field__input) {
	padding-inline: 4px;
}

:deep(.v-data-table tbody td) {
	vertical-align: middle;
}

.pos-cart-actions {
	display: flex;
	flex-wrap: nowrap;
	align-items: center;
	justify-content: center;
	gap: 2px;
}

.pos-num-field :deep(.v-field__input) {
	padding-inline: 6px;
}

/* Keep the currency symbol right next to the number, both pushed to the right edge */
.pos-num-field :deep(.v-text-field__prefix) {
	flex: 1 1 auto;
	justify-content: flex-end;
	padding-inline-end: 2px;
	opacity: 1;
	color: var(--pos-text-secondary);
}

.pos-num-field :deep(.v-text-field__prefix__text) {
	padding: 0;
}

.pos-num-field :deep(input) {
	flex: 0 0 auto;
	field-sizing: content;
	min-width: 4ch;
	width: auto;
}

.pos-num-field :deep(.v-field--disabled) {
	opacity: 1;
}

.pos-num-field :deep(.v-field--disabled input) {
	color: var(--pos-text);
	-webkit-text-fill-color: var(--pos-text);
}

.pos-qty-stepper .return-qty-indicator {
	flex: 0 0 100%;
}

/* Qty stepper: one joined control [ - | qty | + ], same height as the fields */
.pos-qty-group {
	display: inline-flex;
	align-items: stretch;
	height: 38px;
	border: 1px solid var(--pos-border);
	border-radius: var(--pos-radius-md);
	background: var(--pos-surface);
	overflow: hidden;
}

.pos-step-btn.v-btn {
	width: 36px !important;
	height: 100% !important;
	border-radius: 0;
	color: var(--pos-text) !important;
}

.pos-qty-group .pos-qty-field,
.pos-qty-value {
	border-inline: 1px solid var(--pos-divider);
}

.pos-qty-group .pos-qty-field :deep(.v-field__outline) {
	display: none;
}

.pos-qty-group .pos-qty-field :deep(.v-field) {
	height: 100%;
	border-radius: 0;
}

.pos-qty-group .pos-qty-field :deep(input) {
	text-align: center;
	font-weight: 600;
}

.pos-qty-value {
	display: flex;
	align-items: center;
	justify-content: center;
	min-width: 48px;
	padding-inline: 8px;
	font-weight: 600;
	color: var(--pos-text);
}

@media (hover: hover) and (pointer: fine) {
	.pos-step-btn.v-btn:hover {
		background: var(--pos-primary-tint);
		color: var(--pos-primary-text) !important;
	}
}

.pos-qty-group:focus-within {
	border-color: var(--pos-primary);
}

.pos-step-btn:focus-visible,
.pos-edit-btn:focus-visible {
	outline: 2px solid var(--pos-primary);
	outline-offset: 2px;
}

.pos-discount-pill {
	display: inline-block;
	padding: 2px 8px;
	border-radius: 999px;
	background: var(--pos-success-tint);
	color: #15803d;
	font-size: var(--pos-font-meta);
	font-weight: 700;
}

/* #15803d is the light-theme green for small text (4.5:1 on the tint); dark theme uses its own green. */
.v-theme--dark .pos-discount-pill {
	color: var(--pos-success);
}

.pos-discount-none {
	color: var(--pos-text-secondary);
}

/* Rate and amount read as plain text until hovered or focused (still editable) */
.pos-num-field :deep(.v-field--variant-outlined .v-field__outline__start),
.pos-num-field :deep(.v-field--variant-outlined .v-field__outline__end),
.pos-num-field :deep(.v-field--variant-outlined .v-field__outline__notch::before),
.pos-num-field :deep(.v-field--variant-outlined .v-field__outline__notch::after) {
	border-color: transparent;
}

.pos-num-field :deep(.v-field--variant-outlined) {
	background: transparent !important;
}

@media (hover: hover) and (pointer: fine) {
	.pos-num-field:hover :deep(.v-field__outline *),
	.pos-num-field :deep(.v-field--focused .v-field__outline *) {
		border-color: var(--pos-border);
	}
}

.pos-cart-name {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}

.pos-cart-name__title {
	font-size: var(--pos-font-product-name);
	font-weight: 600;
	line-height: 1.3;
	color: var(--pos-text);
}

.pos-cart-name__code {
	font-size: var(--pos-font-meta);
	color: var(--pos-text-secondary);
}

/* Numbers align: rate and amount to the right, quantity centred. */
.pos-num-field :deep(input) {
	text-align: right;
}

.pos-qty-field :deep(input) {
	text-align: center;
}

/* Strip under the cart: Clear Cart left, item count and total qty right */
.pos-cart-strip {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: var(--pos-space-3);
	padding: 6px var(--pos-space-3);
	border-top: 1px solid var(--pos-divider);
	font-size: var(--pos-font-body);
	font-weight: 600;
	color: var(--pos-text);
}

.pos-cart-strip__totals {
	display: flex;
	align-items: center;
	gap: var(--pos-space-3);
}

.pos-cart-strip__sep {
	width: 1px;
	height: 14px;
	background: var(--pos-divider);
}

.pos-clear-cart-btn.v-btn {
	color: var(--pos-danger);
	text-transform: none;
	letter-spacing: 0;
	font-weight: 600;
}

/* Footer: totals on the left, actions on the right */
.pos-invoice-footer.pos-footer-section {
	background: var(--pos-surface) !important;
	border: 1px solid var(--pos-border) !important;
	border-radius: var(--pos-radius-lg) !important;
	box-shadow: var(--pos-shadow-sm) !important;
	padding: var(--pos-space-3) !important;
}

.pos-footer-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: var(--pos-space-3);
	align-items: stretch;
}

.pos-actions {
	display: flex;
	flex-direction: column;
	gap: var(--pos-space-2);
	min-width: 0;
}

.pos-totals {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: var(--pos-space-3) var(--pos-space-2);
	align-content: start;
	min-width: 0;
	padding-top: 6px; /* room for the floating outlined labels */
}

.pos-foot-field :deep(input) {
	text-align: right;
	font-weight: 600;
	color: var(--pos-text);
}

.pos-foot-field :deep(.v-field__prefix),
.pos-foot-field :deep(.v-field__suffix) {
	color: var(--pos-text-secondary);
}

.pos-foot-field--total :deep(.v-field) {
	background: var(--pos-primary-tint);
}

.pos-foot-field--total :deep(input),
.pos-foot-field--total :deep(.v-field__prefix) {
	color: var(--pos-primary-text);
	font-weight: 700;
	font-size: 22px;
	opacity: 1;
}

.pos-actions {
	justify-content: space-between;
}

.pos-actions__grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: var(--pos-space-2);
}

.pos-action-btn.v-btn {
	height: var(--pos-btn-height);
	min-width: 0;
	background: var(--pos-surface);
	color: var(--pos-text);
	border: 1px solid var(--pos-border);
	border-radius: var(--pos-radius-md);
	box-shadow: none;
	text-transform: none;
	letter-spacing: 0;
	font-size: var(--pos-font-body);
	font-weight: 600;
}

@media (hover: hover) and (pointer: fine) {
	.pos-action-btn.v-btn:hover {
		border-color: var(--pos-primary);
	}
}

.pos-action-btn--danger.v-btn {
	color: var(--pos-danger);
}

.pos-action-btn.v-btn:focus-visible,
.pos-pay-btn.v-btn:focus-visible {
	outline: 2px solid var(--pos-primary-text);
	outline-offset: 2px;
}

/* Pay: #0097a7 fill with a large bold label (3.51:1 is only enough for large bold text). */
.pos-pay-btn.v-btn {
	height: 52px;
	background: var(--pos-primary-fill);
	color: var(--pos-on-primary);
	border-radius: var(--pos-radius-md);
	box-shadow: var(--pos-shadow-md);
	text-transform: none;
	letter-spacing: 0.2px;
}

@media (hover: hover) and (pointer: fine) {
	.pos-pay-btn.v-btn:hover {
		background: var(--pos-primary-hover);
	}
}

.pos-pay-btn__label {
	font-size: 18px;
	font-weight: 700;
}

.pos-pay-btn.v-btn.v-btn--disabled {
	background: var(--pos-divider) !important;
	color: var(--pos-text-secondary) !important;
	box-shadow: none;
	opacity: 1;
}


/* Footer responds to its own width (the cart pane is narrow on tablets). */
.pos-invoice-footer.pos-footer-section {
	container-type: inline-size;
}

@container (max-width: 520px) {
	.pos-footer-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}

@media (max-width: 767px) {
	.pos-pay-btn.v-btn,
	.pos-action-btn.v-btn {
		min-height: 48px;
	}
}
</style>
