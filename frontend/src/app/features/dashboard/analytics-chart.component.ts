import { Component, EventEmitter, Input, Output } from '@angular/core';
import * as echarts from 'echarts/core';
import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { NgxEchartsDirective, provideEchartsCore } from 'ngx-echarts';
import type { ECharts, EChartsOption } from 'echarts';

echarts.use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

@Component({
  selector: 'app-analytics-chart',
  standalone: true,
  imports: [NgxEchartsDirective],
  providers: [provideEchartsCore({ echarts })],
  template: `
    <article class="card chart-card">
      <header class="chart-header">
        <div>
          <h2>{{ title }}</h2>
          @if (subtitle) { <p>{{ subtitle }}</p> }
        </div>
        @if (hasData && !loading) {
          <button type="button" class="btn btn-ghost btn-sm" (click)="exportPng()" aria-label="Export chart as PNG">
            Export PNG
          </button>
        }
      </header>
      @if (loading) {
        <div class="chart-state"><span class="spinner"></span> Loading chart data…</div>
      } @else if (error) {
        <div class="chart-state chart-error">{{ error }}</div>
      } @else if (!hasData) {
        <div class="chart-state">{{ emptyMessage }}</div>
      } @else {
        <div class="chart-container" [style.height.px]="height">
          <div
            echarts
            class="chart"
            [options]="chartOptions"
            [autoResize]="true"
            (chartInit)="onChartInit($event)"
            (chartClick)="chartClick.emit($event)">
          </div>
        </div>
      }
    </article>
  `,
  styles: [`
    :host { display: block; min-width: 0; }
    .chart-card { min-width: 0; }
    .chart-header { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
    .chart-header p { color: var(--muted); font-size: 12px; margin: 4px 0 0; }
    .chart-container { width: 100%; overflow: hidden; }
    .chart { width: 100%; height: 100% !important; min-height: 0; }
    .chart-state { min-height: 220px; display: flex; align-items: center; justify-content: center; gap: 10px; color: var(--muted); font-size: 13px; text-align: center; padding: 20px; }
    .chart-error { color: var(--danger); }
  `],
})
export class AnalyticsChartComponent {
  @Input({ required: true }) title = '';
  @Input() subtitle = '';
  chartOptions: EChartsOption = {};
  @Input() loading = false;
  @Input() hasData = false;
  @Input() emptyMessage = 'No data available for the selected filters.';
  @Input() error = '';
  @Input() height = 280;
  @Output() chartClick = new EventEmitter<unknown>();

  private chart?: ECharts;
  private optionSignature = '';

  @Input()
  set option(value: EChartsOption) {
    const signature = JSON.stringify(value);
    if (signature !== this.optionSignature) {
      this.optionSignature = signature;
      this.chartOptions = value;
    }
  }

  onChartInit(chart: ECharts): void {
    this.chart = chart;
  }

  exportPng(): void {
    if (!this.chart) return;
    const anchor = document.createElement('a');
    anchor.href = this.chart.getDataURL({ type: 'png', pixelRatio: 2, backgroundColor: '#ffffff' });
    anchor.download = `${this.title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.png`;
    anchor.click();
  }
}
