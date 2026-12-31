import { ZONE_COOKIE } from "./time";

/**
 * Runs in the page's head before anything is drawn (MS-172, ADR-180). It keeps the browser's zone in a
 * cookie, renewed on every load because Safari drops script cookies after a week. If the server had to guess
 * and guessed wrong, or the reader has traveled, it hides the page and loads it once more, so the wrong
 * times are never seen and React never meets text it didn't render. Without cookies it leaves the page be.
 *
 * `rendered` is the zone this page was made in, already checked by isTimeZone.
 */
export const zoneScript = (rendered: string) => `(function(){try{
var z=Intl.DateTimeFormat().resolvedOptions().timeZone,n=${JSON.stringify(ZONE_COOKIE)};
if(!z)return;
var had=("; "+document.cookie+";").indexOf("; "+n+"="+z+";")>=0;
document.cookie=n+"="+z+";path=/;max-age=31536000;samesite=lax"+(location.protocol==="https:"?";secure":"");
if(had||z===${JSON.stringify(rendered)}||("; "+document.cookie+";").indexOf("; "+n+"="+z+";")<0)return;
var s=document.createElement("style");s.textContent="html{visibility:hidden}";document.head.appendChild(s);
setTimeout(function(){s.remove()},4000);
location.reload();
}catch(e){}})()`;
