async page => {
  const failures = [];
  page.on("pageerror", error => failures.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") failures.push(message.text());
  });
  const readStatus = () => page.locator("#status").innerText();
  const check = (predicate, reason) => {
    if (!predicate) throw new Error(reason);
  };
  await page.goto("http://127.0.0.1:18764/");
  for (const [width, height] of [[1366, 768], [792, 840], [390, 700]]) {
    await page.setViewportSize({width, height});
    const field = await page.locator("#field").boundingBox();
    const restart = await page.locator("#restart").boundingBox();
    check(field && Math.abs(field.width - field.height) < 2 &&
      field.x + field.width <= width && restart.y + restart.height <= height,
      `Layout exceeds ${width} × ${height}`);
  }
  await page.keyboard.press("ArrowUp");
  check(await readStatus() === "8 moves left", "Invalid move spent a turn");
  for (const key of ["ArrowRight", "ArrowDown"]) {
    for (let count = 0; count < 4; count++) await page.keyboard.press(key);
  }
  check(await readStatus() === "Beacon reached!", "Keyboard did not reach beacon");
  const touchPage = await page.context().browser().newPage({
    viewport: {width: 390, height: 700}, hasTouch: true, isMobile: true
  });
  touchPage.on("pageerror", error => failures.push(error.message));
  await touchPage.goto("http://127.0.0.1:18764/");
  for (const index of [1, 2, 3, 4, 9, 14, 19, 24]) {
    await touchPage.locator(".tile").nth(index).tap();
  }
  check(await touchPage.locator("#status").innerText() === "Beacon reached!",
    "Emulated touch did not reach beacon");
  await touchPage.locator("#restart").tap();
  check(await touchPage.locator("#status").innerText() === "8 moves left", "Restart failed");
  await touchPage.context().close();
  check(!failures.length, failures.join("\n"));
  return "Desktop, near-square and portrait fit; keyboard and emulated touch passed";
}
