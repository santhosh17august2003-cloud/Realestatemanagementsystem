import { useEffect, useState } from 'react';

function PaginatedDataTable({ rows, columns, emptyMessage, rowKey = (row) => row.id }) {
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const start = (currentPage - 1) * pageSize;
  const visibleRows = rows.slice(start, start + pageSize);

  useEffect(() => {
    setPage((current) => Math.min(current, pageCount));
  }, [pageCount]);

  return (
    <div className="seller-table-card">
      <div className="seller-table-scroll">
        <table className="seller-data-table">
          <thead><tr>{columns.map((column) => <th scope="col" key={column.label}>{column.label}</th>)}</tr></thead>
          <tbody>{visibleRows.length ? visibleRows.map((row, index) => (
            <tr key={rowKey(row) ?? start + index}>
              {columns.map((column) => <td key={column.label}>{column.render(row)}</td>)}
            </tr>
          )) : <tr><td className="seller-table-empty" colSpan={columns.length}>{emptyMessage}</td></tr>}</tbody>
        </table>
      </div>
      <div className="seller-table-pagination">
        <span className="seller-table-count">{rows.length ? `Showing ${start + 1}–${Math.min(start + pageSize, rows.length)} of ${rows.length}` : '0 records'}</span>
        <label className="seller-page-size">Rows
          <select aria-label="Payment table rows per page" value={pageSize} onChange={(event) => { setPageSize(Number(event.target.value)); setPage(1); }}>
            <option value={5}>5</option><option value={10}>10</option><option value={20}>20</option>
          </select>
        </label>
        <div className="seller-page-controls">
          <button type="button" className="outline-button" disabled={currentPage <= 1} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</button>
          <span>Page {currentPage} of {pageCount}</span>
          <button type="button" className="outline-button" disabled={currentPage >= pageCount} onClick={() => setPage((current) => Math.min(pageCount, current + 1))}>Next</button>
        </div>
      </div>
    </div>
  );
}

export default PaginatedDataTable;
