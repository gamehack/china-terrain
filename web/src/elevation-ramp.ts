/** Ellipsoidal height only; colors do not express land cover or coastlines. */
export const ELEVATION_STOPS: [number,string][] = [
 [-11000,"#0a2444"],[-2000,"#285b86"],[-500,"#476e89"],[-150,"#557c8b"],
 [-30,"#70979d"],[0,"#79999c"],[30,"#8ca58f"],[100,"#a4ad85"],[300,"#a7af7f"],
 [1400,"#8f9e77"],[3400,"#bcad87"],[5000,"#b79b83"],[6600,"#dcd4c3"],[9000,"#fcfaf1"]
];
export const RAMP_WIDTH=4096;
export function rampCSS(min=-11000,max=9000){
 const stops=ELEVATION_STOPS.filter(([h])=>h>=min&&h<=max);
 return "linear-gradient(90deg,"+stops.map(([h,c])=>c+" "+((h-min)/(max-min)*100).toFixed(4)+"%").join(",")+")";
}
