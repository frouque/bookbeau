import { Injectable } from '@angular/core';

export interface RuntimeConfigData {
  apiBaseUrl: string;
  salonId: number;
}

@Injectable({ providedIn: 'root' })
export class RuntimeConfigService {
  private config?: RuntimeConfigData;

  async load(): Promise<void> {
    const response = await fetch('/assets/config.json');
    if (!response.ok) {
      throw new Error(`Could not load runtime configuration (${response.status}).`);
    }

    const config: unknown = await response.json();
    if (
      typeof config !== 'object' ||
      config === null ||
      !('apiBaseUrl' in config) ||
      typeof config.apiBaseUrl !== 'string' ||
      !('salonId' in config) ||
      typeof config.salonId !== 'number'
    ) {
      throw new Error('Runtime configuration must provide apiBaseUrl and salonId.');
    }
    this.config = config as RuntimeConfigData;
  }

  get value(): RuntimeConfigData {
    if (!this.config) {
      throw new Error('Runtime configuration has not been loaded.');
    }
    return this.config;
  }
}
