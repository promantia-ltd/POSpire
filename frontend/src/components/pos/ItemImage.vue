<template>
	<div class="item-image" :class="{ 'item-image--compact': compact }">
		<v-img
			v-if="showImage"
			:src="src"
			:aspect-ratio="aspectRatio"
			:height="height"
			:cover="cover"
			class="item-image__media"
			@error="hasError = true"
		>
			<slot></slot>
		</v-img>
		<div
			v-else
			class="item-image__placeholder"
			:class="{ 'item-image__placeholder--initials': initials }"
			:style="placeholderStyle"
		>
			<span v-if="initials" class="item-image__initials" aria-hidden="true">{{ initials }}</span>
			<v-icon v-else :size="compact ? 18 : 42" icon="mdi-image-off-outline" />
			<slot></slot>
		</div>
	</div>
</template>

<script>
// Soft background / dark text pairs; every pair is above 4.5:1 contrast.
const TINTS = [
	["#d9f4f7", "#06646d"],
	["#e0e7ff", "#3730a3"],
	["#fef3c7", "#92400e"],
	["#ffe4e6", "#9f1239"],
	["#dcfce7", "#166534"],
	["#ede9fe", "#5b21b6"],
];

export default {
	name: "ItemImage",
	props: {
		src: { type: String, default: "" },
		aspectRatio: { type: [Number, String], default: 1 },
		height: { type: [Number, String], default: undefined },
		cover: { type: Boolean, default: true },
		compact: { type: Boolean, default: false },
		// Item name: without an image, shows its initials on a tint picked from the name.
		name: { type: String, default: "" },
	},
	data() {
		return {
			hasError: false,
		};
	},
	computed: {
		showImage() {
			return Boolean(this.src) && !this.hasError;
		},
		initials() {
			const words = this.name.match(/\p{L}[\p{L}\p{N}']*/gu) || [];
			return words
				.slice(0, 2)
				.map((w) => w[0])
				.join("")
				.toUpperCase();
		},
		placeholderStyle() {
			const style = {};
			if (this.height) {
				style.height = typeof this.height === "number" ? `${this.height}px` : this.height;
			}
			if (this.initials) {
				let hash = 0;
				for (const ch of this.name) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
				const [bg, fg] = TINTS[hash % TINTS.length];
				style.background = bg;
				style.color = fg;
			}
			return style;
		},
	},
	watch: {
		src() {
			this.hasError = false;
		},
	},
};
</script>

<style scoped>
.item-image {
	width: 100%;
	height: 100%;
}

.item-image__media {
	width: 100%;
	height: 100%;
}

.item-image__placeholder {
	width: 100%;
	height: 100%;
	min-height: 100%;
	display: flex;
	align-items: center;
	justify-content: center;
	position: relative;
	overflow: hidden;
	background: var(--pospire-surface-soft);
	color: var(--pospire-text-faint);
	border: 1px solid var(--pospire-border-subtle);
}

.item-image__placeholder--initials {
	border: 0;
}

.item-image__initials {
	font-size: 28px;
	font-weight: 700;
	letter-spacing: 0.5px;
	line-height: 1;
	user-select: none;
}

.item-image--compact .item-image__initials {
	font-size: 14px;
}

.item-image--compact .item-image__placeholder {
	border-radius: 999px;
	border: 0;
}
</style>
