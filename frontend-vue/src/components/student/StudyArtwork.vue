<template>
  <!-- 展开的书与知识节点，纯装饰，不承载学习数据 -->
  <svg class="study-art" viewBox="0 0 260 215" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="cover" x1="42" y1="144" x2="215" y2="175" gradientUnits="userSpaceOnUse">
        <stop stop-color="#546ded" /><stop offset="1" stop-color="#303991" />
      </linearGradient>
      <linearGradient id="page" x1="70" y1="95" x2="140" y2="155" gradientUnits="userSpaceOnUse">
        <stop stop-color="white" /><stop offset="1" stop-color="#cbd8ff" />
      </linearGradient>
    </defs>
    <circle cx="149" cy="115" r="95" fill="#cfddff" opacity=".65" />
    <ellipse cx="143" cy="179" rx="94" ry="13" fill="#8197e0" opacity=".22" />
    <g stroke="#8099ed" stroke-width="1.5">
      <path d="m75 70 43-32 64 39 28-38M118 38l12 89m52-50-52 50L75 70" stroke-dasharray="5 4" />
      <circle cx="75" cy="70" r="7" fill="#5673ed" stroke="white" stroke-width="3" />
      <circle cx="182" cy="77" r="9" fill="#48bdaa" stroke="white" stroke-width="3" />
      <circle cx="210" cy="39" r="5" fill="white" />
      <circle cx="118" cy="38" r="10" fill="#ffb543" stroke="white" stroke-width="4" />
    </g>
    <path d="M23 135 106 92l128 43v8l-92 44q-6 3-13 0L23 143z" fill="url(#cover)" />
    <path d="m33 128 75-34 117 33v13l-91 40-101-41z" fill="#a9bdf8" />
    <path d="M33 128q60-17 101 2v46q-33-24-101-42z" fill="white" />
    <path d="M134 176q28-26 91-42v-7l-91 3z" fill="#eff4ff" />
    <path d="M134 173 53 133l-5-16 25-19q40 3 74 34z" fill="#b5c7ff" />
    <path d="M134 173q-23-32-95-52l50-31q49 12 70 40z" fill="url(#page)" />
    <path d="M134 173q15-37 83-54l-37-26q-31 7-48 34z" fill="white" />
    <path d="m175 140 15 9v23l-7-3-8 10z" fill="#ffb543" />
    <g stroke="#bbcbf8" stroke-width="3.5" stroke-linecap="round">
      <path d="M94 106q22 8 33 19m-47-11q20 6 40 21m-53-13q23 7 38 17M154 130l24-17m-29 30q21-17 41-23" />
    </g>
    <path d="m35 65 3 9 9 3-9 3-3 9-3-9-9-3 9-3zM230 78l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" fill="#7388f1" />
  </svg>
</template>
