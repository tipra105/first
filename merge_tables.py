import pandas as pd


def sort_nodupkey(df_a, by):
    """Equivalent to: proc sort data=a nodupkey out=b; by c; run;"""
    return df_a.sort_values(by=by).drop_duplicates(subset=by, keep="first")

def merge_tables(table_a_path, table_b_path, key, how="left", output_path=None):
    df_a = pd.read_csv(table_a_path)
    df_b = pd.read_csv(table_b_path)

    merged = df_a.merge(df_b, on=key, how=how)

    if output_path:
        merged.to_csv(output_path, index=False)

    return merged


if __name__ == "__main__":
    merged_df = merge_tables(
        table_a_path="table_a.csv",
        table_b_path="table_b.csv",
        key="C",
        how="left",
        output_path="merged_output.csv",
    )
    print(merged_df.head())
