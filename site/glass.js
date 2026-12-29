// The page's one picture: two clubs' flags with the team names printed on them,
// and liquid glass that bends them. Glass shapes are read from the page's own
// elements ([data-glass]), so whatever moves an element moves its glass.
const MAX = 16;
const VERT = `#version 300 es
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}`;
const FRAG = `#version 300 es
precision highp float;
out vec4 o;
uniform vec2 uRes,uLight;uniform float uDpr,uT,uMix,uSplit,uSeam,uLean,uDim,uK,uTextA,uTextB,uWave;
uniform vec3 uH0,uA0,uH1,uA1;uniform sampler2D uOld,uNew;
uniform int uN;uniform vec4 uR[${MAX}],uP[${MAX}];

float box(vec2 p,vec4 r,float k){vec2 q=abs(p-r.xy)-r.zw+k;return length(max(q,0.))+min(max(q.x,q.y),0.)-k;}
float smin(float a,float b,float k){if(k<.5)return min(a,b);float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
// Distance to the nearest glass of the first layer; f gets that glass's frost.
float thin; // half the thickness of the glass last found
float map(vec2 p,out float f){
  float g=1e5,d=1e5,near=1e5;f=0.;thin=99.;
  for(int i=0;i<uN;i++){if(uP[i].w>1.5)continue;float e=box(p,uR[i],uP[i].x);
    if(e<near){near=e;thin=min(uR[i].z,uR[i].w);}
    if(uP[i].z>.5)g=smin(g,e,uK);else if(e<d){d=e;f=uP[i].y;}}
  if(g<d){f=.12;return g;}return d;}
float map(vec2 p){float f;return map(p,f);}

vec3 scene(vec2 p,float soft){
  vec2 uv=p/uRes,u=p/min(uRes.x,uRes.y);
  float t=uT;
  // Folds of cloth: a slow wave, and a finer one riding on it.
  float a=u.x*3.1+sin(u.y*1.7+t*.32)*.9+t*.42,b=u.x*6.3-u.y*2.6+sin(a)*.8-t*.55;
  float fold=cos(a)*.62+cos(b)*.38;
  vec2 ripple=vec2(cos(a)*1.4,sin(a)*2.2)*uWave;
  // The home flag lies above and the away one below; between them the seam climbs through the draw's glass.
  float along=uv.y,across=uv.x;
  float seam=along-uSeam+uLean*tanh((uv.x-uSplit)*5.)+.008*sin(across*5.+t*.5)*uWave+.004*sin(across*13.-t*.7)*uWave;
  float w=.0012+soft*.05,s=smoothstep(-w,w,seam);
  float front=smoothstep(0.,.16,uMix*1.4-across*.75-along*.25-.02+.03*sin(along*9.+t));
  vec3 h=mix(uH0,uH1,front),v=mix(uA0,uA1,front);
  vec3 c=mix(h,v,s);
  c*=.86+.2*fold;                                                 // light over the folds
  c*=1.-.3*s*exp(-max(seam,0.)*(22.+soft*-10.));                  // the home flag lies on top
  vec2 q=(p+ripple)/uRes;float lod=max(soft*5.,.3);
  float ink=0.;
  float ya=q.y+uTextA,yb=q.y+uTextB;
  if(ya>0.&&ya<1.)ink=max(ink,textureLod(uOld,vec2(q.x,ya),lod).r);
  if(yb>0.&&yb<1.)ink=max(ink,textureLod(uNew,vec2(q.x,yb),lod).r);
  c=mix(c,vec3(.985)*(.965+.035*fold),ink);
  return c*(1.-uDim);}

void main(){
  vec2 p=vec2(gl_FragCoord.x,uRes.y*uDpr-gl_FragCoord.y)/uDpr;
  float f,d=map(p,f),deep=min(30.,thin*.8);
  vec3 c;
  if(d>.8){c=scene(p,0.);c*=1.-.26*exp(-max(d-1.,0.)/20.);}
  else if(-d>=deep){                                                 // away from the edges nothing bends
    c=scene(p,clamp(f+.05,0.,1.))*(1.-.1-.38*f*f)+.05;}
  else{
    vec2 e=vec2(.8,0);
    vec2 n=vec2(map(p+e.xy)-map(p-e.xy),map(p+e.yx)-map(p-e.yx));n/=max(length(n),1e-4);
    float t=clamp(-d/deep,0.,1.),h=sqrt(1.-(1.-t)*(1.-t)),bend=(1.-h);
    vec2 off=n*bend*deep*min(1.5,thin/55.);                                        // a rounded edge gathers in the picture around it
    float soft=clamp(f+.05,0.,1.);
    c=vec3(scene(p+off*.88,soft).r,scene(p+off,soft).g,scene(p+off*1.12,soft).b);
    c*=1.-.1-.38*f*f;                                             // thicker frost, deeper tint
    c+=.05+.05*bend;
    float lit=dot(n,uLight),spec=pow(abs(lit),4.);
    float rim=smoothstep(2.6,.4,-d);
    c+=rim*(.16+.84*spec)*.85;
    c+=pow(1.-t,3.)*(.05+.2*pow(max(lit,0.),2.));                  // light caught inside the edge
    c*=1.-.16*pow(1.-t,2.)*pow(max(-lit,0.),2.);
    if(d>-.8){vec3 out_=scene(p,0.)*.74;c=mix(c,out_,smoothstep(-.8,.8,d));}
  }
  for(int i=0;i<uN;i++){if(uP[i].w<1.5)continue;float e2=box(p,uR[i],uP[i].x);if(e2>1.)continue;
    vec2 m=p-uR[i].xy;float in_=smoothstep(.8,-.8,e2),r2=smoothstep(2.2,.2,-e2)*in_;
    c+=in_*.2+r2*.5*(.35+.65*pow(abs(dot(normalize(m+1e-3),uLight)),2.));}
  o=vec4(min(c,1.),1);}`;

const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);

export class Glass {
  /** Throws where WebGL 2 is missing. */
  constructor(canvas, calm) {
    const gl = canvas.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "high-performance" });
    if (!gl) throw new Error("no WebGL 2");
    Object.assign(this, { canvas, gl, calm });
    const program = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, code); gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.bindVertexArray(gl.createVertexArray());
    this.at = (name) => (this.places[name] ??= gl.getUniformLocation(program, name));
    this.places = {};
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); // keeps the letters' soft edges
    this.kept = new Map();
    for (const unit of [0, 1]) {
      this.show(unit, unit);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 1, 1, 0, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array([0]));
    }
    gl.uniform1i(this.at("uOld"), 0); gl.uniform1i(this.at("uNew"), 1);
    this.look = { mix: 1, split: 0.5, seam: 0.5, lean: 0, dim: 0, k: 0, textA: 2, textB: 0, scroll: 0, lx: -0.55, ly: -0.83 };
    this.colours = { h0: "#333333", a0: "#333333", h1: "#333333", a1: "#333333" };
    this.scale = Math.min(devicePixelRatio || 1, 1.5); // a sharper picture hardly looks different, but takes nearly twice the work
    this.paced = []; this.was = null;
    this.size();
  }

  size() {
    this.W = innerWidth; this.H = this.canvas.clientHeight || innerHeight;
    this.canvas.width = Math.round(this.W * this.scale); this.canvas.height = Math.round(this.H * this.scale);
    this.gl.viewport(0, 0, this.canvas.width, this.canvas.height);
  }

  /** Puts a kept picture on the cloth. unit 0 is the leaving picture, 1 the coming one. */
  show(unit, name) {
    const { gl, kept } = this, fresh = !kept.has(name);
    if (fresh) kept.set(name, gl.createTexture());
    gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, kept.get(name));
    if (!fresh) return;
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  }

  /** Sends a picture to the graphics card ahead of time. That is slow; showing it later is not. */
  keep(name, picture) {
    const { gl } = this;
    this.show(2, name); // a place that is never drawn
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, picture);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /** Keeps a picture and shows it at once. */
  print(unit, picture) { this.keep(unit, picture); this.show(unit, unit); }

  shapes() {
    const rects = [], props = [];
    for (const node of document.querySelectorAll("[data-glass]")) {
      if (rects.length === MAX * 4) break;
      if (node.checkVisibility?.({ visibilityProperty: true }) === false || Number(node.style.opacity || 1) < 0.02) continue;
      const r = node.getBoundingClientRect();
      if (r.bottom < -40 || r.top > this.H + 40 || r.width < 2 || r.height < 2) continue;
      const { r: radius, frost, group, layer } = node.dataset;
      rects.push(r.left + r.width / 2, r.top + r.height / 2, r.width / 2, r.height / 2);
      props.push(Math.min(this.W < 760 && radius > 32 ? 32 : Number(radius ?? 999), r.width / 2, r.height / 2), Number(frost ?? 0.12), Number(group ?? 0), Number(layer ?? 1));
    }
    return [rects, props];
  }

  draw(seconds, shapes = this.shapes()) {
    const { gl, look, at, colours } = this;
    const [rects, props] = shapes;
    gl.uniform2f(at("uRes"), this.W, this.H);
    gl.uniform1f(at("uDpr"), this.scale);
    gl.uniform1f(at("uT"), this.calm.matches ? 4 : seconds);
    gl.uniform1f(at("uWave"), 1);
    gl.uniform1f(at("uMix"), look.mix); gl.uniform1f(at("uSplit"), look.split); gl.uniform1f(at("uSeam"), look.seam); gl.uniform1f(at("uLean"), look.lean);
    gl.uniform1f(at("uDim"), look.dim); gl.uniform1f(at("uK"), look.k);
    gl.uniform1f(at("uTextA"), look.textA + look.scroll); gl.uniform1f(at("uTextB"), look.textB + look.scroll);
    const long = Math.hypot(look.lx, look.ly);
    gl.uniform2f(at("uLight"), look.lx / long, look.ly / long);
    for (const [name, key] of [["uH0", "h0"], ["uA0", "a0"], ["uH1", "h1"], ["uA1", "a1"]]) gl.uniform3fv(at(name), rgb(colours[key]));
    gl.uniform1i(at("uN"), rects.length / 4);
    if (rects.length) { gl.uniform4fv(at("uR"), rects); gl.uniform4fv(at("uP"), props); }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  /**
   * Draws fewer dots on a machine that cannot keep up: 60 pictures a second leave 17 ms for each.
   * Where fewer dots don't help, the screen itself is slow (saving battery, say), and the sharp picture comes back for good.
   */
  pace(ms) {
    if (ms > 250 || this.paced.push(ms) < 45) return;
    const typical = this.paced.sort((a, b) => a - b)[22]; this.paced = [];
    if (this.settled || typical <= 19) return;
    if (this.was && typical > this.was.typical * 0.85) { this.scale = this.was.scale; this.settled = true; }
    else if (this.scale > 0.75) { this.was = { typical, scale: this.scale }; this.scale = this.scale > 1 ? 1 : 0.75; }
    else return;
    this.size();
  }
}
