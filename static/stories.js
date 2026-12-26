// Original vector illustrations for local, opt-in demo libraries.
function building(ind){
 const scenes={
 apparel:`<path fill="#e4eebd" d="M70 143V34h130v109z"/><rect x="82" y="78" width="64" height="65" fill="#8ab89d"/><rect x="156" y="78" width="33" height="65" fill="#306658"/>
 <path fill="#fffbe9" d="M102 99l8-4q5 7 10 0l9 4 6 10-8 5-3-4v18h-20v-18l-4 4-7-5z"/>
 <path d="M115 96v-4c6-2 3-8-1-6m51 28h1M75 46h117"/>
 <path fill="#fffae5" d="M70 49h130l10 20q0 14-19 5-8 8-18 0-10 8-19 0-10 8-19 0-11 8-19 0-10 8-19 0-9 8-18 0-18 8-18-5z"/>
 <path fill="#31765e" stroke="none" d="M86 50h14l-3 21q-9 8-18 1zM117 50h14l4 22q-9 8-18 0zM148 50h14l11 22q-8 8-18 0zM180 50h17l11 20q0 6-16 3z"/>
 <path d="M45 140v-32m1 5q-16-7-9-28 14 0 8 28 4-18 18-15 4 12-17 20" fill="#5c936b"/><path d="M33 122h24l-4 20H37z" fill="#e78c64"/>`,
 food:`<path d="M54 142h172l-11-14H65z" fill="#d58556"/><path d="M82 75q0 55 59 55t59-55z" fill="#fff9df"/>
 <path d="M83 79c-6-25 115-26 117 0 0 15-110 15-117 0z" fill="#eead4f"/>
 <path d="M95 78q20-15 40 0t41 0M103 67q15-8 31 0t29 3m-70 37q55 15 96 0"/>
 <g fill="#f8f7d4"><ellipse cx="119" cy="73" rx="15" ry="10"/><circle cx="119" cy="73" r="6" fill="#e78746"/></g>
 <path d="m150 78 61-55m-48 55 64-47" stroke-width="5"/><path d="M114 50c-16-12 13-14-1-30m24 26c-13-13 14-12 2-31M85 53c-10-9 9-14 0-23" fill="none" stroke="#fff6d8" stroke-width="4"/>
 <path d="M33 117h31l-4 25H38z" fill="#bb5439"/><path d="M61 122q18-1 8 13h-7"/>`,
 factory:`<path d="M66 142h-4l4-109h24l3 109" fill="#f6e7c3"/><path d="M63 49h27m-27 8h28"/><path d="M48 143V87l52-31v29l52-29v29l51-29v87Z" fill="#f7f1db"/>
 <path d="m48 86 52-33m0 33 52-33m0 33 51-33" stroke-width="5"/>
 <rect x="68" y="98" width="30" height="20" fill="#83a69e"/><path d="M83 99v19m-15-10h30"/>
 <path d="M115 143V99h45v44m-45-33h45m-45 10h45m-45 10h45" fill="#4b8377"/>
 <path d="M174 116h34v27h-34zm34 4h26v23h-26zm-22-29h29v25h-29zm7 0v9h13v-9m-26 25v11h13v-11m21 4v9h12v-9" fill="#dd975a"/>
 <path d="M85 21q16-18 47 2t51 0" stroke="white" stroke-width="4"/>`}
 return `<svg viewBox="0 0 274 170" fill="none" aria-hidden="true"><circle cx="220" cy="46" r="24" fill="#fff5c8" opacity=".85"/><ellipse cx="140" cy="145" rx="116" ry="7" fill="#263c31" opacity=".09"/><g stroke="#203d37" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"><path d="M18 143h238M23 137h4m206-6h2"/>${scenes[ind]}</g></svg>`
}
export const stories={
 apparel:{name:'南桥试衣间',desc:'一店七题，从主理人到新款试穿',illustration:building('apparel')},
 food:{name:'沿河家常菜',desc:'备料出餐、后厨日常、点餐指南',illustration:building('food')},
 factory:{name:'成木样品间',desc:'木工打样、车间走访、样件核验',illustration:building('factory')}
}
