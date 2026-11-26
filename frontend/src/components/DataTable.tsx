import { memo } from "react";
import type { CellValue } from "../lib/types";

// Render giá trị bằng React text để dữ liệu nguồn chứa HTML không được thực thi.
// Giữ thứ tự cột từ backend và phân biệt null với chuỗi rỗng, số 0 hoặc false.
// memo: bảng tới 500 dòng không render lại khi component cha đổi state khác (vd. gõ phím).
export const DataTable = memo(function DataTable({
  columns,
  rows,
  caption,
}: {
  columns: string[];
  rows: Record<string, CellValue>[];
  caption: string;
}) {
  return (
    <div
      className="table-scroll"
      tabIndex={0}
      role="region"
      aria-label={caption}
    >
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((column, i) => (
              <th key={`${column}-${i}`} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length ? (
            rows.map((row, i) => (
              <tr key={i}>
                {columns.map((column, j) => (
                  <td key={`${column}-${j}`}>
                    {row[column] == null ? (
                      <span className="null-value">NULL</span>
                    ) : (
                      String(row[column])
                    )}
                  </td>
                ))}
              </tr>
            ))
          ) : (
            <tr>
              <td className="empty-cell" colSpan={Math.max(1, columns.length)}>
                Không có dòng dữ liệu.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
});
