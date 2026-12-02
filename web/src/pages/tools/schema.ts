import type { CatalogTool, JsonSchema } from '../../data/types';

export interface ParameterRow {
  name: string;
  type: string;
  required: boolean;
  defaultValue: string | null;
  description: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function typeName(value: unknown): string | null {
  return isRecord(value) && typeof value.type === 'string' ? value.type : null;
}

export function typeLabel(property: JsonSchema): string {
  if (Array.isArray(property.anyOf)) {
    const types = property.anyOf.map(typeName).filter((type): type is string => type !== null);
    return types.length > 0 ? types.join(' or ') : 'unknown';
  }
  const type = typeName(property);
  const values = Array.isArray(property.enum)
    ? property.enum.filter((value) => typeof value === 'string' || typeof value === 'number')
    : [];
  if (values.length > 0) {
    const list = values.join(', ');
    return type ? `${type} (${list})` : list;
  }
  return type ?? 'unknown';
}

export function defaultLabel(property: JsonSchema): string | null {
  if (!Object.prototype.hasOwnProperty.call(property, 'default')) return null;
  const value = property.default;
  if (value === null) return 'null';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

export function parameters(tool: CatalogTool): ParameterRow[] {
  const properties = isRecord(tool.input_schema.properties) ? tool.input_schema.properties : {};
  const required = Array.isArray(tool.input_schema.required)
    ? tool.input_schema.required.filter((name): name is string => typeof name === 'string')
    : [];
  return Object.entries(properties).map(([name, raw]) => {
    const property = isRecord(raw) ? raw : {};
    return {
      name,
      type: typeLabel(property),
      required: required.includes(name),
      defaultValue: defaultLabel(property),
      description: typeof property.description === 'string' ? property.description.trim() : '',
    };
  });
}

export function schemaTitle(schema: JsonSchema): string | null {
  return typeof schema.title === 'string' ? schema.title : null;
}

export function paragraphs(text: string): string[] {
  return text
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.replace(/\s+/g, ' ').trim())
    .filter((paragraph) => paragraph.length > 0);
}
