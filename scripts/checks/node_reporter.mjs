// Chỉ xuất metadata từng test; không ghi DOM, raw response hay stack vào JSON chung.
export default async function* reporter(events) {
  for await (const event of events) {
    if (["test:pass", "test:fail"].includes(event.type) && event.data.details?.type !== "suite") {
      const data = event.data;
      yield "@@CHECK@@" + JSON.stringify({kind: "case", id: data.name,
        status: event.type === "test:pass" && !data.skip && !data.todo ? "passed" : "failed",
        error_type: event.type === "test:fail" ? "NodeTestFailure" : data.skip || data.todo ? "SkippedTest" : null,
        seconds: (data.details.duration_ms ?? 0) / 1000}) + "\n";
    }
  }
}
