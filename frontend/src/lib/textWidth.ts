export function textWidth(text: string, fontSize = 16): number {
  let em = 0;
  for (const char of text) {
    if (/[ .,:;'!|()ijlI[\]]/.test(char)) em += 0.36;
    else if (/[mwMW@%—]/.test(char)) em += 1;
    else if (char.codePointAt(0)! >= 0x2e80) em += 1.25;
    else if (/[\p{Lu}\d]/u.test(char)) em += 0.74;
    else em += 0.62;
  }
  return em * fontSize;
}
