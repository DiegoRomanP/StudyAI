const ANIMATIONS = "animate, animateTransform, animateMotion";

export function svgDataUri(svg: string): string {
  let binary = "";
  for (const byte of new TextEncoder().encode(svg)) binary += String.fromCharCode(byte);
  return `data:image/svg+xml;base64,${btoa(binary)}`;
}

export function hasAnimation(svg: string): boolean {
  return /<(?:\w+:)?animate/.test(svg);
}

export function stepFrame(svg: string, hiddenIds: string[], play: number): string {
  const frame = new DOMParser().parseFromString(svg, "image/svg+xml");
  for (const group of Array.from(frame.getElementsByTagName("g"))) {
    if (hiddenIds.includes(group.getAttribute("id") ?? "")) group.setAttribute("display", "none");
  }
  if (play === 0) {
    frame.querySelectorAll(ANIMATIONS).forEach((animation) => animation.remove());
  } else {
    frame.documentElement.appendChild(frame.createComment(String(play)));
  }
  return svgDataUri(new XMLSerializer().serializeToString(frame));
}
