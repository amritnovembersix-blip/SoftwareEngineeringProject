import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render } from "@testing-library/react";
import Markdown from "../components/Markdown.jsx";

afterEach(cleanup);

describe("Markdown (the analyst's replies)", () => {
  it("renders bold, italic and code instead of showing the marks", () => {
    const { container } = render(<Markdown text={"**3 students** need *more* support on `9-10.W.1.A`."} />);
    expect(container.querySelector("strong").textContent).toBe("3 students");
    expect(container.querySelector("em").textContent).toBe("more");
    expect(container.querySelector("code").textContent).toBe("9-10.W.1.A");
    expect(container.textContent).not.toContain("*");
  });

  it("keeps paragraphs and line breaks", () => {
    const { container } = render(<Markdown text={"First paragraph.\n\nSecond, line one.\nLine two."} />);
    const paras = container.querySelectorAll("p");
    expect(paras).toHaveLength(2);
    expect(paras[1].querySelectorAll("br")).toHaveLength(1);
  });

  it("renders bullet and numbered lists", () => {
    const { container } = render(<Markdown text={"Groups:\n- **a1b2** argument\n- c3d4 commas\n\n1. One\n2. Two"} />);
    expect(container.querySelectorAll("ul li")).toHaveLength(2);
    expect(container.querySelectorAll("ol li")).toHaveLength(2);
    expect(container.querySelector("ul li strong").textContent).toBe("a1b2");
  });

  it("nests an indented bullet under the item above it", () => {
    // A teacher test: growth areas under "Most shared growth areas" came out as bullets beside it.
    const text = "- Most shared growth areas\n  - 9 students on 9-10.W.3.A.b\n  - 7 students on conventions\n- 18 reviewed";
    const { container } = render(<Markdown text={text} />);
    const top = container.querySelectorAll(".md > ul > li");
    expect(top).toHaveLength(2);
    expect(top[0].querySelectorAll(":scope > ul > li")).toHaveLength(2);
    expect(top[0].firstChild.textContent).toBe("Most shared growth areas");
  });

  it("renders ### as a heading and #### as a smaller one", () => {
    const { container } = render(<Markdown text={"### Class overview\n\n#### Growth areas\n\nText."} />);
    expect(container.querySelector("h3").textContent).toBe("Class overview");
    expect(container.querySelector("h4").textContent).toBe("Growth areas");
    expect(container.textContent).not.toContain("#");
  });

  it("never turns text into HTML", () => {
    const { container } = render(<Markdown text={"<img src=x onerror=alert(1)> **ok**"} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });
});
