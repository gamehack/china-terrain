/** A conservative camera floor when increasing height scale. The source
 * domain maximum is below 9km; preserve 1.5km clearance to avoid clipping.
 * At high altitude or when decreasing scale, leave the camera unchanged. */
export function safeHeightForExaggeration(height:number,oldFactor:number,newFactor:number){
 return newFactor>oldFactor?Math.max(height,9000*newFactor+1500):height;
}

/** Cesium GlobeVS supplies exaggerated height to ElevationRampMaterial.
 * Scale its uniforms by the same factor, so labels/colors remain H+N. */
export function rampBoundsForExaggeration(factor:number):[number,number]{
 return [-11000*factor,9000*factor];
}
