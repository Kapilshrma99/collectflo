import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import type { z } from 'zod';
import { Field, FormError } from './Field';
import { applyServerErrors } from './form';
import { Modal } from './Modal';
import { inputClass } from './styles';
import { useToast } from './toastContext';
import { Button } from './ui';

export type FormValues = Record<string, string | boolean>;

export interface FieldSpec {
  name: string;
  label: string;
  type?: 'text' | 'textarea' | 'select' | 'date' | 'money' | 'email' | 'number' | 'password' | 'checkbox';
  options?: { value: string; label: string }[];
  required?: boolean;
  hint?: string;
  autoComplete?: string;
  /** Spans both columns. */
  wide?: boolean;
  show?: (values: FormValues) => boolean;
}

export interface SchemaFormProps<T extends FormValues> {
  schema: z.ZodType<unknown, T>;
  fields: FieldSpec[];
  defaults: T;
  submitLabel: string;
  onSubmit: (values: T) => Promise<unknown>;
  onDone?: () => void;
  onCancel?: () => void;
  success?: string;
  danger?: boolean;
  columns?: 1 | 2;
  readOnly?: boolean;
  footer?: ReactNode;
}

/** Every simple form: validation, server field errors, disabled while saving, toast on success. */
export function SchemaForm<T extends FormValues>({
  schema,
  fields,
  defaults,
  submitLabel,
  onSubmit,
  onDone,
  onCancel,
  success,
  danger,
  columns = 2,
  readOnly,
  footer,
}: SchemaFormProps<T>) {
  const toast = useToast();
  const client = useQueryClient();
  const [formError, setFormError] = useState('');
  const form = useForm<FormValues>({
    resolver: zodResolver(schema as unknown as z.ZodType<FormValues, FormValues>),
    defaultValues: defaults,
  });
  const values = useWatch({ control: form.control }) as FormValues;
  const visible = fields.filter((f) => !f.show || f.show(values));
  const errors = form.formState.errors;

  const submit = form.handleSubmit(async (data) => {
    setFormError('');
    try {
      // The raw values are sent: schemas here validate and never transform.
      await onSubmit({ ...form.getValues(), ...data } as T);
    } catch (error) {
      const names = visible.map((f) => f.name);
      setFormError(applyServerErrors(error, form.setError, names));
      return;
    }
    void client.invalidateQueries();
    if (success) toast.success(success);
    onDone?.();
  });

  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="space-y-4">
      <FormError message={formError} />
      <div className={`grid gap-3 ${columns === 2 ? 'sm:grid-cols-2' : ''}`}>
        {visible.map((spec) => {
          const { name, type = 'text' } = spec;
          const message = errors[name]?.message as string | undefined;
          const span = spec.wide || type === 'textarea' ? 'sm:col-span-full' : '';
          if (type === 'checkbox') {
            return (
              <label key={name} className="flex items-center gap-2 sm:col-span-full">
                <input type="checkbox" disabled={readOnly} {...form.register(name)} />
                {spec.label}
              </label>
            );
          }
          return (
            <Field
              key={name}
              label={spec.label}
              error={message}
              hint={spec.hint}
              required={spec.required}
              className={span}
            >
              {(control) =>
                type === 'textarea' ? (
                  <textarea
                    {...control}
                    {...form.register(name)}
                    readOnly={readOnly}
                    rows={3}
                    className={`${inputClass} h-auto py-1`}
                  />
                ) : type === 'select' ? (
                  <select {...control} {...form.register(name)} disabled={readOnly} className={inputClass}>
                    {spec.options?.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    {...control}
                    {...form.register(name)}
                    type={type === 'money' ? 'text' : type}
                    inputMode={type === 'money' ? 'decimal' : undefined}
                    autoComplete={spec.autoComplete ?? 'off'}
                    readOnly={readOnly}
                    className={`${inputClass} ${type === 'money' ? 'text-right tabular-nums' : ''}`}
                  />
                )
              }
            </Field>
          );
        })}
      </div>
      {footer}
      {!readOnly && (
        <div className="flex justify-end gap-2">
          {onCancel && <Button onClick={onCancel}>Cancel</Button>}
          <Button type="submit" variant={danger ? 'danger' : 'primary'} busy={form.formState.isSubmitting}>
            {submitLabel}
          </Button>
        </div>
      )}
    </form>
  );
}

export function FormModal<T extends FormValues>({
  title,
  onClose,
  intro,
  ...form
}: Omit<SchemaFormProps<T>, 'onDone' | 'onCancel'> & {
  title: string;
  onClose: () => void;
  intro?: ReactNode;
}) {
  return (
    <Modal title={title} onClose={onClose}>
      {intro && <div className="mb-3 text-muted">{intro}</div>}
      <SchemaForm {...form} onDone={onClose} onCancel={onClose} />
    </Modal>
  );
}
