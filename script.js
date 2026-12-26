import {i as reactFactory,t as domFactory} from "./assets/framework-D_rUT4EX.js";
import App from "./assets/page.js";
const react=reactFactory(),dom=domFactory();
const originalFetch=window.fetch.bind(window);
window.fetch=(input,options={})=>{
 const path=typeof input==="string"?input:input.url;
 if(path==="/api/tracker"&&(!options.method||options.method==="GET"))return originalFetch("./data.json",{cache:"no-store"});
 if(path==="/api/sync")return Promise.resolve(new Response(JSON.stringify({ok:true,due:false}),{headers:{"Content-Type":"application/json"}}));
 return originalFetch(input,options);
};
dom.createRoot(document.getElementById("root")).render(react.createElement(App));
const clean=()=>{document.querySelectorAll("button,a").forEach(x=>{if(["Check feeds","Editor sign-in","GitHub Actions workflow"].includes(x.textContent.trim()))x.remove()})};
new MutationObserver(clean).observe(document.getElementById("root"),{subtree:true,childList:true});
