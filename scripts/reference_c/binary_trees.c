/* C reference for binary-trees. */
#include <stdio.h>
#include <stdlib.h>

typedef struct Node { struct Node *left, *right; } Node;
static Node *make(int depth) {
    Node *node = calloc(1, sizeof(Node));
    for (int i = 0; i < depth; i++) {
        Node *parent = calloc(1, sizeof(Node));
        parent->left = node;
        parent->right = node;
        node = parent;
    }
    return node;
}
static int check(Node *node) {
    int count = 0;
    Node **stack = malloc(sizeof(Node*) * 65536);
    int top = 0;
    stack[top++] = node;
    while (top > 0) {
        Node *cur = stack[--top];
        count++;
        if (cur->left) { stack[top++] = cur->left; stack[top++] = cur->right; }
    }
    free(stack);
    return count;
}
int main(int argc, char **argv) {
    int n = argc > 1 ? atoi(argv[1]) : 21;
    int min_depth = 4, max_depth = n > min_depth + 2 ? n : min_depth + 2;
    int stretch = max_depth + 1;
    printf("stretch tree of depth %d\t check: %d\n", stretch, check(make(stretch)));
    Node *long_lived = make(max_depth);
    for (int depth = min_depth; depth <= max_depth; depth += 2) {
        int iterations = 1 << (max_depth - depth + min_depth);
        int total = 0;
        for (int i = 0; i < iterations; i++) {
            total += check(make(depth));
            total += check(make(depth));
        }
        printf("%d\t trees of depth %d\t check: %d\n", iterations, depth, total);
    }
    printf("long lived tree of depth %d\t check: %d\n", max_depth, check(long_lived));
    return 0;
}
