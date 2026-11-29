const products = [
 {id:1,name:"Моторное масло 5W-30, 4 л",category:"Масла и жидкости",sku:"AP-OIL-530",price:3200,icon:"🛢️"},
 {id:2,name:"Масляный фильтр",category:"Фильтры",sku:"AP-FLT-001",price:650,icon:"⚙️"},
 {id:3,name:"Воздушный фильтр",category:"Фильтры",sku:"AP-FLT-002",price:890,icon:"🔧"},
 {id:4,name:"Тормозные колодки (комплект)",category:"Тормозная система",sku:"AP-BRK-010",price:2450,icon:"🧰"},
 {id:5,name:"Свечи зажигания (4 шт.)",category:"Двигатель",sku:"AP-ENG-004",price:1800,icon:"🔩"},
 {id:6,name:"Щётки стеклоочистителя",category:"Аксессуары",sku:"AP-ACC-012",price:1100,icon:"🚘"},
 {id:7,name:"Антифриз, 5 л",category:"Масла и жидкости",sku:"AP-COOL-005",price:950,icon:"💧"},
 {id:8,name:"Аккумулятор 60 А·ч",category:"Электрика",sku:"AP-BAT-060",price:7800,icon:"🔋"}
]; {id:9,name:"Автомобильная лампа H7",category:"Электрика",sku:"AP-LAMP-007",price:750,icon:"💡"}
const money = n => new Intl.NumberFormat("ru-RU").format(n)+" ₽";
let activeCategory="Все товары", cart={};
const categories=["Все товары",...new Set(products.map(p=>p.category))];
const filters=document.querySelector("#filters"), grid=document.querySelector("#productGrid");
function renderFilters(){filters.innerHTML=categories.map(c=>'<button class="filter '+(c===activeCategory?'active':'')+'" data-category="'+c+'">'+c+'</button>').join("");}
function renderProducts(){
 const q=document.querySelector("#searchInput").value.toLowerCase().trim();
 const list=products.filter(p=>(activeCategory==="Все товары"||p.category===activeCategory)&&(`${p.name} ${p.sku} ${p.category}`).toLowerCase().includes(q));
 grid.innerHTML=list.length?list.map(p=>`<article class="product"><div class="product-image">${p.icon}</div><div class="product-info"><span class="product-cat">${p.category}</span><h3>${p.name}</h3><span class="sku">Артикул: ${p.sku}</span><div class="product-bottom"><span class="price">${money(p.price)}</span><button class="add" data-add="${p.id}">В корзину +</button></div></div></article>`).join(""):`<p class="empty">Ничего не найдено. Попробуйте изменить запрос.</p>`;
}
function renderCart(){
 const entries=Object.entries(cart).filter(([,q])=>q>0);
 document.querySelector("#cartCount").textContent=entries.reduce((s,[,q])=>s+q,0);
 document.querySelector("#cartItems").innerHTML=entries.length?entries.map(([id,q])=>{const p=products.find(x=>x.id===+id);return `<div class="cart-row"><div><b>${p.name}</b><small>${money(p.price)} × ${q}</small></div><div class="qty"><button data-qty="${id}" data-delta="-1">−</button>${q}<button data-qty="${id}" data-delta="1">+</button></div></div>`}).join(""):`<p class="empty">Корзина пока пуста.</p>`;
 document.querySelector("#cartTotal").textContent=money(entries.reduce((s,[id,q])=>s+products.find(p=>p.id===+id).price*q,0));
}
function toggleCart(open){document.querySelector("#cartPanel").classList.toggle("open",open);document.querySelector("#overlay").classList.toggle("show",open);}
filters.addEventListener("click",e=>{const b=e.target.closest("[data-category]");if(!b)return;activeCategory=b.dataset.category;renderFilters();renderProducts();});
grid.addEventListener("click",e=>{const b=e.target.closest("[data-add]");if(!b)return;cart[b.dataset.add]=(cart[b.dataset.add]||0)+1;renderCart();});
document.querySelector("#searchInput").addEventListener("input",renderProducts);
document.querySelector("#cartItems").addEventListener("click",e=>{const b=e.target.closest("[data-qty]");if(!b)return;const id=b.dataset.qty;cart[id]=(cart[id]||0)+Number(b.dataset.delta);if(cart[id]<=0)delete cart[id];renderCart();});
document.querySelector("#openCart").onclick=()=>toggleCart(true);
document.querySelector("#closeCart").onclick=()=>toggleCart(false);
document.querySelector("#overlay").onclick=()=>toggleCart(false);
document.querySelector("#checkout").onclick=()=>{if(!Object.keys(cart).length){alert("Сначала добавьте товары в корзину.");return;}document.querySelector("#orderModal").classList.add("show");};
document.querySelector("#closeModal").onclick=()=>document.querySelector("#orderModal").classList.remove("show");
document.querySelector("#orderForm").addEventListener("submit",e=>{e.preventDefault();const data=new FormData(e.target);const lines=Object.entries(cart).map(([id,q])=>{const p=products.find(x=>x.id===+id);return `${p.name} × ${q} — ${money(p.price*q)}`;});const total=Object.entries(cart).reduce((s,[id,q])=>s+products.find(p=>p.id===+id).price*q,0);const message=`Спасибо, ${data.get("name")}! Заявка подготовлена в демо-режиме. Телефон: ${data.get("phone")}. Товары: ${lines.join("; ")}. Итого: ${money(total)}. Для реального приёма заказов подключите сервер или CRM.`;document.querySelector("#formMessage").textContent=message;e.target.reset();});
document.querySelector("#year").textContent=new Date().getFullYear();
renderFilters();renderProducts();renderCart();
