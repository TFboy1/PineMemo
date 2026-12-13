<template>
  <svg class="scene" viewBox="0 0 740 212" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
    <defs>
      <linearGradient id="sky" x2="0.1" y2="1"><stop stop-color="#d6eada"/><stop offset=".6" stop-color="#fff0c9"/><stop offset="1" stop-color="#efc898"/></linearGradient>
      <linearGradient id="mist"><stop stop-color="#e6efe1"/><stop offset=".4" stop-color="#e6efe1" stop-opacity="0"/></linearGradient>
      <path id="pine" d="M0 0l-5 17 3-1-8 14 5-1-10 17 7-2-12 19 8-3-13 20 11-3-16 20 28-4v14h5V93l26 4-15-21 10 3-14-21 10 5L8 43l7 3L5 28l6 3-8-15 3 2z"/>
      <g id="grove"><use href="#pine" transform="translate(0,18) scale(.66)"/><use href="#pine" transform="translate(23,9) scale(.82)"/><use href="#pine" transform="translate(50,24) scale(.64)"/><use href="#pine" transform="translate(67) scale(.91)"/></g>
      <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".68" numOctaves="3" stitchTiles="stitch"/></filter>
    </defs>
    <path fill="url(#sky)" d="M0 0H740V212H0z"/>
    <circle cx="454" cy="64" r="39" fill="#f9b467"/>
    <path d="M344 59q16-7 37-6 14-12 46 1l28 4zm128-19q26-6 46-3 16-8 37-2l33 5z" fill="#fff8d8" opacity=".7"/>
    <g fill="none" stroke="#466658" stroke-width="1.7" stroke-linecap="round"><path d="M354 36q7 0 10 5 1-6 8-8m-44 22q6-1 8 3 2-5 7-6m36-29q4 0 6 3 1-4 5-5"/></g>
    <path fill="#c3d6bc" d="M0 104L70 64l83 30 75-41 67 26 28-6 50 21 42-6 59 12 54-37 33-7 36 13 80-26 63 30v94H0z"/>
    <path fill="#94b7a0" d="M0 114l127-54 84 29 20-3 74 32 19-7 101 9 44-16 67-13 30-18 28 7 87-37 59-7v126H0z"/>
    <path fill="#6f9d88" d="M0 48l105 16 53 26 31 1 72 30 85 16 103-11 100-19 67-34 124-19v104H0z"/>
    <path fill="#dbe7cc" d="M0 135h740v77H0z"/>
    <path fill="#a9ccb8" d="M0 148q200-14 390 3t350-10v71H0z"/>
    <path fill="#fff3c5" d="M393 137h95l-31 4 35 2-75 3 27 4-54 3 70 3-39 4 89 4-72 3 27 7-91-4 12-5-34-3 68-5-65-3 55-6-38-4 51-3z"/>
    <g fill="#4d8271"><path d="M0 88q165 15 202 28t164 23H0zM740 65q-92 11-140 36t-133 34h273z"/><use v-for="index in 10" :key="index" href="#grove" :transform="'translate('+(482+index*29)+','+(112-index*8)+') scale('+(.22+index*.04)+')'"/></g>
    <path fill="#396e5d" d="M122 212q182-16 317-26 42-4 76-22t109-37l116-22v107z"/>
    <g fill="#265949"><use href="#grove" transform="translate(614 48) scale(1.08)"/><use href="#grove" transform="translate(668 -20) scale(1.7)"/><use href="#pine" transform="translate(601 75) scale(.77)"/></g>
    <path fill="#204c42" d="M308 212l75-6 83-21 60-10 31 2 43-14 41 2 99-40v87z"/>
    <g stroke-linecap="round" stroke-linejoin="round">
      <path d="M514 147l-5 33m13-33 5 33m38-39-5 32m13-33 3 33" fill="none" stroke="#193f36" stroke-width="7"/>
      <path d="M502 150l3-28q6-13 17-9l7 5 3 32z" fill="#df733c"/>
      <circle cx="517" cy="104" r="9" fill="#f6c08a"/><path d="M505 105q-1-15 14-12 7 0 9 8l-13 1-2 8z" fill="#243f35"/>
      <path d="M508 118q-12-3-12 8l-2 17q2 6 13 3l5-22z" fill="#33574b"/>
      <path d="M521 120l9 14 13-3" stroke="#f19a54" stroke-width="6" fill="none"/>
      <path d="M554 144l1-33q7-11 19-7 10 4 10 40z" fill="#f5e5ad"/>
      <circle cx="565" cy="96" r="9" fill="#e7ae7b"/><path d="M555 94q3-14 17-8l6 7 2 16-14-5-2-11z" fill="#244739"/>
      <path d="M561 114l-8 11-10-4" fill="none" stroke="#f5e5ad" stroke-width="6"/>
      <path d="M575 108q15 1 15 10l2 19-13 3z" fill="#cc7047"/>
      <path fill="#173d34" d="M587 212l31-23 28 2 38-19 56-18v58z"/>
    </g>
    <path filter="url(#grain)" opacity=".11" d="M0 0H740V212H0z"/>
    <path fill="url(#mist)" d="M0 0H740V212H0z"/>
  </svg>
</template>
