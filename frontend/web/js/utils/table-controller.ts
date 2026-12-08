import DataTable, { Api, Config } from "datatables.net-bs5";
import JSZip from "jszip";
import "datatables.net-buttons-bs5";
import "datatables.net-buttons/js/buttons.html5.mjs";
import "datatables.net-buttons/js/buttons.colVis.mjs";
import "datatables.net-datetime";
import "datatables.net-columncontrol-bs5";
import "datatables.net-datetime";
import "datatables.net-searchbuilder-bs5";
import "datatables.net-searchpanes-bs5";
import "datatables.net-select-bs5";

import { TblStateCallbackFunc } from "../core/types";

DataTable.Buttons.jszip(JSZip);

export class TableController {
  private table: Api<string>;

  constructor(tableId: string, tableConfig: Config) {
    this.table = new DataTable<string>(`#${tableId}`, { ...tableConfig });
  }

  getTable(): Api<string> {
    return this.table;
  }

  getSelectedRows(): string[] {
    return this.table.rows(".selected").ids().toArray();
  }

  set selectedRows(rowIds: string[]) {
    this.table.rows().deselect(); // clear current selection
    if (rowIds.length > 0) {
      this.table.rows(rowIds.map((id) => `#${id}`)).select(); // re-select rows based on state
    }
  }

  /* Remove samples from the table */
  removeSamples(rowIds: string[]): void {
    this.table
      .rows(rowIds.map((id) => `#${id}`))
      .remove()
      .draw();
  }

  // Update cells backed by the existing DOM and redraw without changing page.
  // Temporary solution to get this up and running. Not carefully integrated in the
  // existing systems so might not be the best way to do it. / JW 260915
  updateCells(
    rowIds: string[],
    columnId: string,
    updateCell: (cell: HTMLTableCellElement, rowId: string) => void,
  ): HTMLTableCellElement[] {
    const columnIndex = this.table
      .columns()
      .header()
      .toArray()
      .findIndex((header) => header.dataset.columnId === columnId);
    if (columnIndex === -1) {
      console.error(`Table column not found: ${columnId}`);
      return [];
    }

    const updatedCells: HTMLTableCellElement[] = [];
    rowIds.forEach((rowId) => {
      const cell = this.table.cell(`#${rowId}`, columnIndex);
      const node = cell.node();
      if (node) {
        updateCell(node, rowId);
        cell.invalidate("dom");
        updatedCells.push(node);
      }
    });

    if (updatedCells.length > 0) this.table.draw(false);
    return updatedCells;
  }
}

function manageAddToBasketBtn(selectedRows: string[]): void {
  /* Enable/ disable button for adding samples to the basket */
  const btn = document.getElementById("add-to-basket-btn") as HTMLButtonElement;
  if (btn !== null) btn.disabled = 1 > selectedRows.length;
}

function manageAnnotateQcBtn(selectedRows: string[]): void {
  /* Enable or disable bulk edit qc status button */
  const btn = document.getElementById("toggle-qc-btn") as HTMLButtonElement;
  if (btn !== null) btn.disabled = 1 > selectedRows.length;
}

function manageRemoveSamplesBtn(selectedRows: string[]): void {
  /* Enable or disable bulk edit qc status button */
  const btn = document.getElementById("remove-samples-btn") as HTMLButtonElement;
  if (btn !== null) btn.disabled = selectedRows.length === 0;
}

function manageSelectSimilarBtn(selectedRows: string[]): void {
  /* Enable or disable search for similar samples button */
  const btn = document.getElementById("similar-samples-dropdown-btn") as HTMLButtonElement;
  if (btn !== null) btn.disabled = 1 !== selectedRows.length;
}

export function initSamplesTable(tableId: string, tableConfig: Config): TableController {
  const controller = new TableController(tableId, tableConfig);
  const table = controller.getTable();
  const callbacks: TblStateCallbackFunc[] = [
    manageAddToBasketBtn,
    manageRemoveSamplesBtn,
    manageSelectSimilarBtn,
    manageAnnotateQcBtn,
  ];

  table.on("select deselect", () => {
    // DataTables Select uses this fixed search for "Show only selected".
    if (table.search.fixed("dt-select")) {
      table.draw(false);
    }

    const selectedRows = controller.getSelectedRows();
    for (const callback of callbacks) {
      callback(selectedRows);
    }
  });

  return controller;
}
