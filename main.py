import sys

if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--self-test":
        from trainer.selftest import self_test
        sys.exit(self_test(sys.argv[2]))
    from trainer.ui import main
    main()
